"""Monthly pay. One run is one plant and one month.

Paid days come from the attendance days (present 1, half day 0.5, weekly off and holiday 1, paid leave 1,
unpaid leave and absent 0). A day that is not settled (missing punch, or no row at all) stops the run unless
the person running it accepts those days as unpaid. Days before joining or after leaving are not counted.

Each earning is the full monthly amount times paid days over the days in the month, rounded to the rupee.
Fixed deductions can be switched off from proration. Statutory amounts come from dated rule versions held as
data (`StatutoryRule`), never from code:

- Provident Fund: employee and employer share of the PF wage, which is capped at the rule's ceiling.
- ESI: only while the full-month ESI wage is within the threshold; worked on the earned wage, rounded up.
- Professional Tax: slab on the earned gross, using the rule for the plant's state.

- Overtime: the attendance overtime minutes of the month, paid at `multiplier` times the hourly wage, where the
  hourly wage is the full-month PF-wage components (basic and dearness allowance) over `days_divisor` days and
  `hours_per_day` hours. It is earned wage for ESI and gross for Professional Tax, but not PF wage. Without a
  rule nothing is paid and the payslip warns if there was overtime.

Not built yet: arrears for a mid-month revision (the salary in force on the last day is used for
the whole month), paying bonus and gratuity through a run.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.attendance.models import AttendanceDay
from apps.leave import services as leave_services
from apps.people.models import Employment, Person

from .models import (
    Loan,
    PayrollRun,
    Payslip,
    PayslipLine,
    SalaryAssignment,
    SalaryLine,
    StatutoryRule,
    TaxDeclaration,
)

ZERO = Decimal("0")
ONE = Decimal("1")
HALF = Decimal("0.5")


class PayrollRuleError(ValueError):
    pass


class PayrollForbidden(PayrollRuleError):
    pass


def rupee(value) -> Decimal:
    return Decimal(value).quantize(ONE, rounding=ROUND_HALF_UP)


def rupee_up(value) -> Decimal:
    return Decimal(value).quantize(ONE, rounding=ROUND_CEILING)


def month_days(year: int, month: int) -> tuple[date, date]:
    """First day and the day after the last day of the month."""
    start = date(year, month, 1)
    end = date(year + (month == 12), month % 12 + 1, 1)
    return start, end


# ---- paid days --------------------------------------------------------------------------------------------


@dataclass
class PaidDays:
    days_in_month: int
    employed: int
    paid: Decimal
    lop: Decimal
    unresolved: list[date] = field(default_factory=list)
    last_employed: date | None = None


def paid_days(person, year: int, month: int, plant=None) -> PaidDays:
    start, end = month_days(year, month)
    in_month = Employment.objects.filter(person=person, valid_from__lt=end).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gt=start)
    )
    if plant is not None:
        in_month = in_month.filter(plant=plant)
    periods = list(in_month.values_list("valid_from", "valid_to"))
    rows = {d.date: d for d in AttendanceDay.objects.filter(person=person, date__gte=start, date__lt=end)}

    paid, employed, unresolved, last = ZERO, 0, [], None
    for n in range((end - start).days):
        day = start + timedelta(days=n)
        if not any(f <= day and (t is None or day < t) for f, t in periods):
            continue
        employed += 1
        last = day
        row = rows.get(day)
        status = row.status if row else None
        if status in ("present", "off", "holiday"):
            paid += ONE
        elif status == "half_day":
            paid += HALF
        elif status == "leave":
            req = leave_services.approved_leave_on(person, day)
            if req is None:
                unresolved.append(day)
            elif req.leave_type.is_paid:
                paid += ONE
        elif status != "absent":  # missing punch, or nothing recorded
            unresolved.append(day)
    return PaidDays((end - start).days, employed, paid, Decimal(employed) - paid, unresolved, last)


# ---- salaries -------------------------------------------------------------------------------------------


def salary_on(person, day: date) -> SalaryAssignment | None:
    return (
        SalaryAssignment.objects.filter(person=person, valid_from__lte=day)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=day))
        .prefetch_related("lines__component")
        .first()
    )


@transaction.atomic
def assign_salary(
    *, person, valid_from: date, lines, pf_applicable=True, esi_applicable=True, pt_applicable=True
) -> SalaryAssignment:
    """Start a new salary on `valid_from`, closing the one in force. `lines` is [(component, monthly amount)]."""
    lines = list(lines)
    if not lines:
        raise PayrollRuleError("A salary needs at least one component.")
    seen = set()
    for component, amount in lines:
        if component.id in seen:
            raise PayrollRuleError(f"{component.code} is listed twice.")
        seen.add(component.id)
        if Decimal(str(amount)) < 0:
            raise PayrollRuleError(f"{component.code} cannot be negative.")
    if SalaryAssignment.objects.filter(person=person, valid_from__gte=valid_from).exists():
        raise PayrollRuleError("A salary already starts on or after that date. Revise from a later date.")
    current = (
        SalaryAssignment.objects.filter(person=person, valid_from__lt=valid_from)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=valid_from))
        .first()
    )
    if current:
        current.valid_to = valid_from
        current.save(update_fields=["valid_to", "updated_at"])
    assignment = SalaryAssignment.objects.create(
        person=person,
        valid_from=valid_from,
        pf_applicable=pf_applicable,
        esi_applicable=esi_applicable,
        pt_applicable=pt_applicable,
    )
    for component, amount in lines:
        SalaryLine.objects.create(assignment=assignment, component=component, amount=Decimal(str(amount)))
    return assignment


# ---- loans -----------------------------------------------------------------------------------------------


def give_loan(*, person, amount: Decimal, instalment: Decimal, starts_on: date, note: str, created_by) -> Loan:
    if amount <= 0 or instalment <= 0:
        raise PayrollRuleError("The amount and the monthly instalment must be more than zero.")
    if starts_on.day != 1:
        raise PayrollRuleError("Recovery starts on the first day of a month.")
    return Loan.objects.create(
        person=person, amount=amount, instalment=instalment, starts_on=starts_on, note=note, created_by_id=created_by
    )


def _taken(payslips) -> dict[str, Decimal]:
    """Total taken for each loan across these payslips."""
    totals: dict[str, Decimal] = {}
    for snapshot in payslips.values_list("snapshot", flat=True):
        for loan_id, amount in (snapshot.get("loans") or {}).items():
            totals[loan_id] = totals.get(loan_id, ZERO) + Decimal(amount)
    return totals


def recovered(person) -> dict[str, Decimal]:
    """What has really been repaid: the approved payslips."""
    return _taken(Payslip.objects.filter(person=person, run__status=PayrollRun.Status.APPROVED))


def _loans_due(run, person) -> list[tuple[Loan, Decimal]]:
    """Each running loan and what this run should take. Other drafts for earlier months count as taken, so two
    drafts in a row do not both ask for the last instalment."""
    start, _ = month_days(run.year, run.month)
    earlier = Q(run__year__lt=run.year) | Q(run__year=run.year, run__month__lt=run.month)
    slips = Payslip.objects.filter(person=person).filter(Q(run__status=PayrollRun.Status.APPROVED) | earlier)
    taken = _taken(slips.exclude(run=run))
    due = []
    for loan in Loan.objects.filter(person=person, status=Loan.Status.ACTIVE, starts_on__lte=start):
        left = loan.amount - taken.get(str(loan.id), ZERO)
        if left > 0:
            due.append((loan, min(loan.instalment, left)))
    return due


def _check_loans(run) -> None:
    """Approving must not take more than is owed, whatever order the drafts were built in."""
    for slip in run.payslips.select_related("person"):
        planned = slip.snapshot.get("loans") or {}
        if not planned:
            continue
        repaid = recovered(slip.person)
        for loan in Loan.objects.filter(id__in=planned):
            if (
                loan.status != Loan.Status.ACTIVE
                or repaid.get(str(loan.id), ZERO) + Decimal(planned[str(loan.id)]) > loan.amount
            ):
                raise PayrollRuleError(
                    f"A loan of {slip.person.employee_code} changed since this run was built. Build it again."
                )


# ---- statutory rules -------------------------------------------------------------------------------------

REQUIRED = {
    "pf": ("wage_ceiling", "employee_rate", "employer_rate", "eps_rate"),
    "esi": ("wage_threshold", "employee_rate", "employer_rate"),
    "ot": ("multiplier", "days_divisor", "hours_per_day"),
    "bonus": ("rate", "eligibility_wage", "calculation_ceiling", "min_days"),
    "gratuity": ("days_per_year", "month_days", "min_years", "cap"),
}


OPTIONAL = {"pf": ("eps_wage_ceiling", "edli_wage_ceiling")}


def _number(rules: dict, key: str) -> Decimal:
    try:
        value = Decimal(str(rules[key]))
    except (KeyError, InvalidOperation) as exc:
        raise PayrollRuleError(f"The rule needs a number for {key}.") from exc
    if (
        value < 0
        or ("rate" in key and value > 100)
        or (key in ("days_divisor", "hours_per_day", "month_days") and value == 0)
    ):
        raise PayrollRuleError(f"{key} is out of range.")
    return value


def _check_slabs(rules: dict) -> None:
    slabs = rules.get("slabs")
    if not isinstance(slabs, list) or not slabs:
        raise PayrollRuleError("Professional Tax needs a list of slabs.")
    expected_from = ZERO
    for i, slab in enumerate(slabs):
        try:
            start, amount = Decimal(str(slab["from"])), Decimal(str(slab["amount"]))
            stop = None if slab.get("to") is None else Decimal(str(slab["to"]))
        except (KeyError, InvalidOperation, TypeError, AttributeError) as exc:
            raise PayrollRuleError("Each slab needs from, to and amount.") from exc
        if start != expected_from or amount < 0 or (stop is not None and stop <= start):
            raise PayrollRuleError(
                "Slabs must start at 0, follow each other without gaps and have amounts of 0 or more."
            )
        if stop is None and i != len(slabs) - 1:
            raise PayrollRuleError("Only the last slab can have no upper limit.")
        expected_from = stop if stop is not None else expected_from
    if slabs[-1].get("to") is not None:
        raise PayrollRuleError("The last slab must have no upper limit.")


STATE_KINDS = ("pt", "lwf")


def _check_tds(rules: dict) -> None:
    slabs = rules.get("slabs")
    if not isinstance(slabs, list) or not all(isinstance(s, dict) and "rate" in s for s in slabs):
        raise PayrollRuleError("Each income tax slab needs from, to and rate.")
    _check_slabs({"slabs": [{**s, "amount": s["rate"]} for s in slabs]})
    if any(Decimal(str(s["rate"])) > 100 for s in slabs):
        raise PayrollRuleError("A tax rate cannot be above 100.")
    for key in ("standard_deduction", "rebate_limit", "cess_rate"):
        _number(rules, key)
    limits = rules.get("deduction_limits", {})
    if not isinstance(limits, dict):
        raise PayrollRuleError("Deduction limits are a list of section and limit.")
    for section in limits:
        _number(limits, section)
    steps = rules.get("surcharge", [])
    if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
        raise PayrollRuleError("Each surcharge line needs an income and a rate.")
    above = [_number(s, "above") for s in steps]
    for step in steps:
        _number(step, "rate")
    if above != sorted(set(above)):
        raise PayrollRuleError("List surcharge lines from the lowest income up, each income once.")


def _slab_tax(taxable: Decimal, slabs: list) -> Decimal:
    tax = ZERO
    for slab in slabs:
        low = Decimal(str(slab["from"]))
        high = taxable if slab.get("to") is None else min(taxable, Decimal(str(slab["to"])))
        if high > low:
            tax += (high - low) * Decimal(str(slab["rate"])) / 100
    return tax


def _with_surcharge(tax: Decimal, taxable: Decimal, rules: dict) -> Decimal:
    """Tax plus the surcharge of the highest income line passed. Marginal relief: crossing a line never costs more
    than the income above it."""
    below = ZERO  # surcharge rate on the line before
    passed = None
    for step in rules.get("surcharge", []):
        above, rate = Decimal(str(step["above"])), Decimal(str(step["rate"]))
        if taxable <= above:
            break
        if passed:
            below = passed[1]
        passed = (above, rate)
    if passed is None:
        return tax
    above, rate = passed
    at_line = _slab_tax(above, rules["slabs"]) * (100 + below) / 100
    return min(tax * (100 + rate) / 100, at_line + (taxable - above))


def annual_tax(income, rules: dict, deductions=ZERO) -> Decimal:
    """Tax for a year's salary income: slabs on what is left after the standard deduction (and any declared
    deductions under the old regime); nothing up to the rebate limit, and just above it never more than the
    excess; then surcharge on high incomes; then the cess."""
    taxable = max(Decimal(str(income)) - Decimal(str(deductions)) - Decimal(str(rules["standard_deduction"])), ZERO)
    limit = Decimal(str(rules["rebate_limit"]))
    if taxable <= limit:
        return ZERO
    tax = _slab_tax(taxable, rules["slabs"])
    if limit > 0:
        tax = min(tax, taxable - limit)
    tax = _with_surcharge(tax, taxable, rules)
    return rupee(tax * (100 + Decimal(str(rules["cess_rate"]))) / 100)


def counted_deductions(declaration, limits: dict) -> Decimal:
    """What a declaration is worth: each section is held to the company's limit for it."""
    total = ZERO
    for section, amount in (declaration.deductions if declaration else {}).items():
        if section in limits:
            total += min(Decimal(str(amount)), Decimal(str(limits[section])))
    return total


def _tds_due(
    run, person, assignment, gross: Decimal, rules: dict, old_rules: dict | None = None
) -> tuple[Decimal, str]:
    """This month's share of the year's tax. The year's income is what earlier payslips paid, this month, and a
    full month's salary for each month still to come."""
    first_year = run.year if run.month >= 4 else run.year - 1
    months_left = 12 - (run.month - 4) % 12  # this one included
    this_fy = Q(run__year=first_year, run__month__gte=4) | Q(run__year=first_year + 1, run__month__lte=3)
    earlier = Q(run__year__lt=run.year) | Q(run__year=run.year, run__month__lt=run.month)
    paid_gross = paid_tax = ZERO
    for gross_paid, snapshot in Payslip.objects.filter(this_fy & earlier, person=person).values_list(
        "gross", "snapshot"
    ):
        paid_gross += gross_paid
        paid_tax += Decimal(snapshot.get("tds") or "0")
    full_month = sum((x.amount for x in assignment.lines.all() if x.component.kind == "earning"), ZERO)
    income = paid_gross + gross + full_month * (months_left - 1)
    declaration = TaxDeclaration.objects.filter(person=person, year=first_year).first()
    regime = ""
    if declaration and declaration.regime == "old" and old_rules:
        deducted = counted_deductions(declaration, old_rules.get("deduction_limits", {}))
        tax = annual_tax(income, old_rules, deductions=deducted)
        regime = f", old regime less {deducted}"
    else:
        tax = annual_tax(income, rules)
    due = rupee(max(tax - paid_tax, ZERO) / months_left)
    return due, f"Year's tax {tax} on {income}{regime}, {months_left} months left"


def _check_lwf(rules: dict) -> None:
    months = rules.get("months")
    if not isinstance(months, list) or not months or any(m not in range(1, 13) for m in months):
        raise PayrollRuleError("Say in which months (1 to 12) the Labour Welfare Fund is taken.")
    for key in ("employee_amount", "employer_amount", *(["wage_ceiling"] if "wage_ceiling" in rules else [])):
        _number(rules, key)


def add_rule(*, kind: str, state: str, effective_from: date, rules: dict) -> StatutoryRule:
    if kind not in StatutoryRule.Kind.values:
        raise PayrollRuleError("Unknown rule kind.")
    if effective_from.day != 1:
        raise PayrollRuleError("A rule version starts on the first day of a month.")
    if kind in STATE_KINDS and not state.strip():
        raise PayrollRuleError("Professional Tax and Labour Welfare Fund rules are per state. Say which state.")
    if kind not in STATE_KINDS and state:
        raise PayrollRuleError("Only Professional Tax and Labour Welfare Fund rules have a state.")
    if not isinstance(rules, dict):
        raise PayrollRuleError("The rule must be an object.")
    if kind == "pt":
        _check_slabs(rules)
    elif kind == "lwf":
        _check_lwf(rules)
    elif kind in ("tds", "tds_old"):
        _check_tds(rules)
    else:
        for key in REQUIRED[kind] + tuple(k for k in OPTIONAL.get(kind, ()) if k in rules):
            _number(rules, key)
    if StatutoryRule.objects.filter(kind=kind, state=state, effective_from=effective_from).exists():
        raise PayrollRuleError("There is already a version starting on that date.")
    return StatutoryRule.objects.create(kind=kind, state=state, effective_from=effective_from, rules=rules)


def rule_for(kind: str, month_start: date, state: str = "") -> StatutoryRule | None:
    found = StatutoryRule.objects.filter(kind=kind, effective_from__lte=month_start)
    found = found.filter(state__iexact=state) if kind in STATE_KINDS else found.filter(state="")
    return found.order_by("-effective_from").first()


# ---- runs ------------------------------------------------------------------------------------------------


def create_run(*, year: int, month: int, plant, created_by) -> PayrollRun:
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        raise PayrollRuleError("That is not a valid month.")
    if PayrollRun.objects.filter(year=year, month=month, plant=plant).exists():
        raise PayrollRuleError(f"There is already a run for {plant.name}, {month:02d}/{year}.")
    return PayrollRun.objects.create(year=year, month=month, plant=plant, created_by_id=created_by)


def _line(slip, code, name, kind, amount, order, basis=""):
    return PayslipLine(payslip=slip, code=code, name=name, kind=kind, amount=amount, sort_order=order, basis=basis)


def _slip(run, person, assignment, days: PaidDays, rules: dict) -> tuple[Payslip, list[PayslipLine]]:
    start, _ = month_days(run.year, run.month)
    factor = days.paid / Decimal(days.days_in_month)
    warnings, lines = [], []
    slip = Payslip(
        run=run,
        person=person,
        days_in_month=days.days_in_month,
        paid_days=days.paid,
        lop_days=days.lop,
        gross=ZERO,
        deductions=ZERO,
        net=ZERO,
        employer_cost=ZERO,
    )

    gross = deductions = pf_wage = esi_wage = esi_full = ZERO
    for sl in sorted(assignment.lines.all(), key=lambda x: (x.component.sort_order, x.component.code)):
        comp = sl.component
        earned = rupee(sl.amount * factor) if comp.prorate else rupee(sl.amount)
        basis = (
            f"{sl.amount} for the full month x {days.paid} of {days.days_in_month} days" if comp.prorate else "Fixed"
        )
        if comp.kind == "earning":
            gross += earned
            if comp.pf_wage:
                pf_wage += earned
            if comp.esi_wage:
                esi_wage += earned
                esi_full += sl.amount
            lines.append(_line(slip, comp.code, comp.name, "earning", earned, 100 + comp.sort_order, basis))
        else:
            deductions += earned
            lines.append(_line(slip, comp.code, comp.name, "deduction", earned, 500 + comp.sort_order, basis))

    employer = ZERO
    snapshot_rules = {}
    state = run.plant.state

    overtime_info = None
    ot_minutes = (
        AttendanceDay.objects.filter(
            person=person, date__gte=start, date__lt=month_days(run.year, run.month)[1]
        ).aggregate(total=Sum("overtime_minutes"))["total"]
        or 0
    )
    if ot_minutes:
        ot = rules.get("ot")
        wage = sum(
            (sl.amount for sl in assignment.lines.all() if sl.component.kind == "earning" and sl.component.pf_wage),
            ZERO,
        )
        if ot is None:
            warnings.append("Overtime was recorded but no Overtime rule is in force for this month, so none was paid.")
        elif wage <= 0:
            warnings.append(
                "Overtime was recorded but no pay component is marked as PF wage, so no hourly wage was worked out."
            )
        else:
            r = ot.rules
            per_hour = (
                wage
                * Decimal(str(r["multiplier"]))
                / Decimal(str(r["days_divisor"]))
                / Decimal(str(r["hours_per_day"]))
            )
            hours = (Decimal(ot_minutes) / 60).quantize(Decimal("0.01"))
            amount = rupee(per_hour * Decimal(ot_minutes) / 60)
            gross += amount
            esi_wage += amount
            lines.append(
                _line(
                    slip,
                    "OT",
                    "Overtime",
                    "earning",
                    amount,
                    190,
                    f"{hours} hours at {per_hour.quantize(Decimal('0.01'))} an hour",
                )
            )
            overtime_info = {
                "minutes": ot_minutes,
                "hours": str(hours),
                "rate": str(per_hour.quantize(Decimal("0.01"))),
            }
            snapshot_rules["ot"] = ot.effective_from.isoformat()

    pf = rules.get("pf")
    pf_info = None
    if assignment.pf_applicable and pf and pf_wage > 0:
        r = pf.rules
        wage = min(pf_wage, Decimal(str(r["wage_ceiling"])))
        ee = rupee(wage * Decimal(str(r["employee_rate"])) / 100)
        er = rupee(wage * Decimal(str(r["employer_rate"])) / 100)
        # the pension and insurance wages can have lower ceilings than the contribution itself
        eps_wage = min(wage, Decimal(str(r.get("eps_wage_ceiling", r["wage_ceiling"]))))
        edli_wage = min(wage, Decimal(str(r.get("edli_wage_ceiling", r["wage_ceiling"]))))
        eps = min(rupee(eps_wage * Decimal(str(r["eps_rate"])) / 100), er)
        deductions += ee
        employer += er
        lines.append(
            _line(slip, "PF_EE", "Provident Fund (employee)", "deduction", ee, 600, f"{r['employee_rate']}% of {wage}")
        )
        lines.append(
            _line(slip, "PF_ER", "Provident Fund (employer)", "employer", er, 700, f"{r['employer_rate']}% of {wage}")
        )
        pf_info = {
            "wage": str(wage),
            "eps_wage": str(eps_wage),
            "edli_wage": str(edli_wage),
            "employee": str(ee),
            "employer": str(er),
            "pension_part": str(eps),
            "provident_part": str(er - eps),
        }
        snapshot_rules["pf"] = pf.effective_from.isoformat()
    elif assignment.pf_applicable and not pf and pf_wage > 0:
        warnings.append("No Provident Fund rule is in force for this month, so none was worked out.")

    esi = rules.get("esi")
    esi_eligible = None
    if assignment.esi_applicable and esi and esi_full > 0:
        r = esi.rules
        esi_eligible = esi_full <= Decimal(str(r["wage_threshold"]))
        snapshot_rules["esi"] = esi.effective_from.isoformat()
        if esi_eligible:
            ee = rupee_up(esi_wage * Decimal(str(r["employee_rate"])) / 100)
            er = rupee_up(esi_wage * Decimal(str(r["employer_rate"])) / 100)
            deductions += ee
            employer += er
            lines.append(
                _line(slip, "ESI_EE", "ESI (employee)", "deduction", ee, 610, f"{r['employee_rate']}% of {esi_wage}")
            )
            lines.append(
                _line(slip, "ESI_ER", "ESI (employer)", "employer", er, 710, f"{r['employer_rate']}% of {esi_wage}")
            )
    elif assignment.esi_applicable and not esi and esi_full > 0:
        warnings.append("No ESI rule is in force for this month, so none was worked out.")

    pt = rules.get("pt")
    if assignment.pt_applicable and gross > 0:
        if pt is None:
            warnings.append(
                f"No Professional Tax rule for {state or 'the plant (no state set)'}, so none was worked out."
            )
        else:
            snapshot_rules["pt"] = pt.effective_from.isoformat()
            for slab in pt.rules["slabs"]:
                top = slab.get("to")
                if gross >= Decimal(str(slab["from"])) and (top is None or gross < Decimal(str(top))):
                    amount = rupee(Decimal(str(slab["amount"])))
                    if amount > 0:
                        deductions += amount
                        lines.append(
                            _line(slip, "PT", "Professional Tax", "deduction", amount, 620, f"Slab for {gross}")
                        )
                    break

    # Labour Welfare Fund: a flat amount from both sides, only in the months the state's rule names. Not every
    # state has one, so a missing rule is not warned about.
    lwf = rules.get("lwf")
    if lwf and gross > 0 and run.month in lwf.rules["months"]:
        r = lwf.rules
        ceiling = r.get("wage_ceiling")
        if ceiling is None or gross <= Decimal(str(ceiling)):
            ee, er = rupee(r["employee_amount"]), rupee(r["employer_amount"])
            deductions += ee
            employer += er
            basis = f"{state} rule for this month"
            lines.append(_line(slip, "LWF_EE", "Labour Welfare Fund (employee)", "deduction", ee, 630, basis))
            lines.append(_line(slip, "LWF_ER", "Labour Welfare Fund (employer)", "employer", er, 720, basis))
            snapshot_rules["lwf"] = lwf.effective_from.isoformat()

    tds_taken = ZERO
    tds = rules.get("tds")
    if tds and gross > 0:
        old = rules.get("tds_old")
        due, basis = _tds_due(run, person, assignment, gross, tds.rules, old.rules if old else None)
        tds_taken = min(due, max(gross - deductions, ZERO))
        if tds_taken > 0:
            deductions += tds_taken
            lines.append(_line(slip, "TDS", "Income tax (TDS)", "deduction", tds_taken, 630, basis[:120]))
            snapshot_rules["tds"] = tds.effective_from.isoformat()
            if old and "old regime" in basis:
                snapshot_rules["tds_old"] = old.effective_from.isoformat()

    # loans come last, out of what is left after everything else
    loans = {}
    for loan, due in _loans_due(run, person):
        amount = min(due, max(gross - deductions, ZERO))
        if amount < due:
            warnings.append("Pay was too low for the full loan instalment; the rest stays owed.")
        if amount > 0:
            deductions += amount
            loans[str(loan.id)] = str(amount)
            basis = loan.note or "Loan or advance"
            lines.append(_line(slip, "LOAN", "Loan recovery", "deduction", amount, 640, basis[:120]))

    slip.gross, slip.deductions, slip.net, slip.employer_cost = gross, deductions, gross - deductions, employer
    slip.snapshot = {
        "salary_from": assignment.valid_from.isoformat(),
        "employed_days": days.employed,
        "unresolved_days": [d.isoformat() for d in days.unresolved],
        "rules": snapshot_rules,
        "pf": pf_info,
        "esi_eligible": esi_eligible,
        "esi_wage": str(esi_wage) if esi_eligible else None,
        "overtime": overtime_info,
        "loans": loans,
        "tds": str(tds_taken),
        "warnings": warnings,
    }
    return slip, lines


@transaction.atomic
def generate(run: PayrollRun, *, allow_unresolved: bool = False, generated_by=None) -> dict:
    """(Re)build every payslip of a draft run. Nothing changes if a rule is broken."""
    if run.status != PayrollRun.Status.DRAFT:
        raise PayrollRuleError("This run is approved. It cannot be rebuilt.")
    start, end = month_days(run.year, run.month)
    people = (
        Person.objects.filter(
            id__in=Employment.objects.filter(plant=run.plant, valid_from__lt=end)
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=start))
            .values("person_id")
        )
        .order_by("employee_code")
        .distinct()
    )
    rules = {
        "pf": rule_for("pf", start),
        "esi": rule_for("esi", start),
        "pt": rule_for("pt", start, run.plant.state),
        "ot": rule_for("ot", start),
        "lwf": rule_for("lwf", start, run.plant.state),
        "tds": rule_for("tds", start),
        "tds_old": rule_for("tds_old", start),
    }

    work, no_salary, blocked = [], [], []
    for person in people:
        days = paid_days(person, run.year, run.month, plant=run.plant)
        if days.employed == 0:
            continue
        assignment = salary_on(person, days.last_employed)
        if assignment is None:
            no_salary.append(person.employee_code)
            continue
        if days.unresolved and not allow_unresolved:
            blocked.append(f"{person.employee_code} ({len(days.unresolved)} day{'s' * (len(days.unresolved) != 1)})")
        work.append((person, assignment, days))
    if blocked:
        raise PayrollRuleError(
            "These people have days that are not settled yet (missing punch or nothing recorded): "
            + ", ".join(blocked)
            + ". Fix them in attendance, or run again accepting those days as unpaid."
        )

    run.payslips.all().delete()
    unresolved_people = 0
    total_gross = total_net = ZERO
    for person, assignment, days in work:
        slip, lines = _slip(run, person, assignment, days, rules)
        slip.save()
        PayslipLine.objects.bulk_create([_with_tenant(line, slip) for line in lines])
        unresolved_people += bool(days.unresolved)
        total_gross += slip.gross
        total_net += slip.net
    run.summary = {
        "payslips": len(work),
        "no_salary": no_salary,
        "unresolved": unresolved_people,
        "gross": str(total_gross),
        "net": str(total_net),
        "missing_rules": [k for k, v in rules.items() if v is None and k not in ("ot", "lwf", "tds", "tds_old")],
    }
    run.generated_by_id = generated_by
    run.generated_at = timezone.now()
    run.save(update_fields=["summary", "generated_by_id", "generated_at", "updated_at"])
    return run.summary


def _with_tenant(line: PayslipLine, slip: Payslip) -> PayslipLine:
    line.tenant_id = slip.tenant_id  # bulk_create skips save(), which is where the tenant is normally filled in
    return line


@transaction.atomic
def approve(run: PayrollRun, *, approved_by) -> PayrollRun:
    """Freeze a run. Someone who created or built it cannot also approve it."""
    if run.status != PayrollRun.Status.DRAFT:
        raise PayrollRuleError("This run is already approved.")
    if not run.payslips.exists():
        raise PayrollRuleError("There are no payslips to approve. Build the run first.")
    if approved_by in (run.created_by_id, run.generated_by_id):
        raise PayrollForbidden("The person who prepared this run cannot approve it. Ask someone else.")
    _check_loans(run)
    run.status = PayrollRun.Status.APPROVED
    run.approved_by_id = approved_by
    run.approved_at = timezone.now()
    run.save(update_fields=["status", "approved_by_id", "approved_at", "updated_at"])
    return run


# ---- bank advice -----------------------------------------------------------------------------------------


def bank_advice(run: PayrollRun) -> tuple[list[dict], list[dict]]:
    """Who is paid how much, where: (rows, skipped). Only for an approved run. A person with nothing to pay or
    no primary bank account is skipped, with the reason, instead of being left out silently."""
    from apps.people.models import PersonBankAccount

    if run.status != PayrollRun.Status.APPROVED:
        raise PayrollRuleError("The bank file can be made once the run is approved.")
    accounts = {
        a.person_id: a
        for a in PersonBankAccount.objects.filter(person_id__in=run.payslips.values("person_id"), is_primary=True)
    }
    narration = f"Salary {date(run.year, run.month, 1):%B %Y}"
    rows, skipped = [], []
    for slip in run.payslips.select_related("person").order_by("person__employee_code"):
        code = slip.person.employee_code
        account = accounts.get(slip.person_id)
        if slip.net <= 0:
            skipped.append({"employee_code": code, "reason": "Nothing to pay"})
        elif account is None:
            skipped.append({"employee_code": code, "reason": "No bank account on file"})
        else:
            rows.append(
                {
                    "employee_code": code,
                    "name": account.holder_name,
                    "account_number": account.account_number,
                    "ifsc": account.ifsc,
                    "bank": account.bank_name,
                    "amount": slip.net,
                    "narration": narration,
                }
            )
    return rows, skipped


def return_files(run: PayrollRun) -> dict:
    """Rows for the PF (ECR) and ESI monthly return files of an approved run, and who is left out and why.
    Account-style identifiers (UAN, ESI number) are read here and only ever leave through the download views."""
    from apps.people.models import PersonStatutory

    if run.status != PayrollRun.Status.APPROVED:
        raise PayrollRuleError("The return files can be made once the run is approved.")
    ids = {x.person_id: x for x in PersonStatutory.objects.filter(person_id__in=run.payslips.values("person_id"))}
    pf, esi, pf_skipped, esi_skipped = [], [], [], []
    slips = run.payslips.select_related("person").prefetch_related("lines").order_by("person__employee_code")
    for slip in slips:
        code, lines = slip.person.employee_code, {x.code: x for x in slip.lines.all()}
        stat = ids.get(slip.person_id)
        if "PF_EE" in lines:
            info = slip.snapshot.get("pf") or {}
            uan = stat.uan if stat else ""
            if not uan:
                pf_skipped.append({"employee_code": code, "reason": "No UAN on file"})
            else:
                wage = Decimal(info["wage"])
                pf.append(
                    {
                        "uan": uan,
                        "name": slip.person.full_name,
                        "gross": slip.gross,
                        "epf_wage": wage,
                        "eps_wage": Decimal(info.get("eps_wage", wage)),
                        "edli_wage": Decimal(info.get("edli_wage", wage)),
                        "epf_ee": Decimal(info["employee"]),
                        "eps_er": Decimal(info["pension_part"]),
                        "diff_er": Decimal(info["provident_part"]),
                        "ncp_days": int(slip.lop_days.to_integral_value(rounding=ROUND_CEILING)),
                    }
                )
        if "ESI_EE" in lines:
            number = stat.esi_number if stat else ""
            if not number:
                esi_skipped.append({"employee_code": code, "reason": "No ESI number on file"})
            else:
                esi.append(
                    {
                        "number": number,
                        "name": slip.person.full_name,
                        "days": int(slip.paid_days.to_integral_value(rounding=ROUND_CEILING)),
                        "wages": Decimal(slip.snapshot.get("esi_wage") or slip.gross),
                    }
                )
    return {"pf": pf, "esi": esi, "pf_skipped": pf_skipped, "esi_skipped": esi_skipped}
