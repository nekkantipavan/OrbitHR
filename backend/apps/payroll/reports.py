"""Read-only payroll reports: bonus for a financial year, gratuity owed, and what changed since last month.

Rates, ceilings and qualifying periods are dated rules the company enters (`bonus`, `gratuity`), never code.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Q

from apps.assets.models import AssetIssue
from apps.leave import services as leave_services
from apps.leave.models import LeaveType
from apps.people.models import Employment, Person, PersonBankAccount

from .models import Loan, PayrollRun, Payslip
from .services import ZERO, PayrollRuleError, month_days, recovered, rule_for, rupee, salary_on


def _wage_codes(assignment) -> set[str]:
    """The components that make up basic and dearness pay: those marked as PF wage."""
    return {x.component.code for x in assignment.lines.all() if x.component.kind == "earning" and x.component.pf_wage}


def _monthly_wage(assignment) -> Decimal:
    codes = _wage_codes(assignment)
    return sum((x.amount for x in assignment.lines.all() if x.component.code in codes), ZERO)


def bonus(plant, year: int) -> dict:
    """Financial year `year` is April `year` to March `year + 1`. Only approved payslips count."""
    rule = rule_for("bonus", date(year + 1, 3, 1))
    if rule is None:
        raise PayrollRuleError("Enter a Bonus rule in Payroll settings first.")
    r = {k: Decimal(str(v)) for k, v in rule.rules.items()}
    slips = (
        Payslip.objects.filter(run__plant=plant, run__status=PayrollRun.Status.APPROVED)
        .filter(Q(run__year=year, run__month__gte=4) | Q(run__year=year + 1, run__month__lte=3))
        .select_related("person", "run")
        .prefetch_related("lines")
        .order_by("person__employee_code")
    )
    people: dict = {}
    for slip in slips:
        row = people.setdefault(slip.person_id, {"person": slip.person, "days": ZERO, "wage": ZERO})
        row["days"] += slip.paid_days
        assignment = salary_on(slip.person, date.fromisoformat(slip.snapshot["salary_from"]))
        if assignment is None or _monthly_wage(assignment) > r["eligibility_wage"]:
            continue
        codes = _wage_codes(assignment)
        earned = sum((x.amount for x in slip.lines.all() if x.code in codes), ZERO)
        ceiling = rupee(r["calculation_ceiling"] * slip.paid_days / slip.days_in_month)
        row["wage"] += min(earned, ceiling)
    rows = []
    for row in people.values():
        if row["days"] < r["min_days"] or row["wage"] <= 0:
            continue
        rows.append(row | {"bonus": rupee(row["wage"] * r["rate"] / 100)})
    return {"rows": rows, "total": sum((x["bonus"] for x in rows), ZERO)}


def _service(start: date, on: date) -> tuple[int, int]:
    """Completed years and the months left over."""
    months = (on.year - start.year) * 12 + on.month - start.month - (on.day < start.day)
    return divmod(max(months, 0), 12)


def _gratuity_for(person, on: date, r: dict) -> dict:
    start = person.joined_on or (
        Employment.objects.filter(person=person).order_by("valid_from").values_list("valid_from", flat=True).first()
    )
    years, months = _service(start, on) if start else (0, 0)
    eligible = years >= r["min_years"]
    counted = years + (1 if eligible and months >= 6 else 0)
    assignment = salary_on(person, on)
    wage = _monthly_wage(assignment) if assignment else ZERO
    amount = ZERO
    if eligible:
        amount = min(rupee(wage * r["days_per_year"] * counted / r["month_days"]), r["cap"])
    return {"person": person, "joined": start, "years": counted, "eligible": eligible, "wage": wage, "amount": amount}


def gratuity(plant, on: date) -> dict:
    """What would be owed to each person at this plant if they left on `on`."""
    rule = rule_for("gratuity", on)
    if rule is None:
        raise PayrollRuleError("Enter a Gratuity rule in Payroll settings first.")
    r = {k: Decimal(str(v)) for k, v in rule.rules.items()}
    at_plant = (
        Employment.objects.filter(plant=plant, valid_from__lte=on)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=on))
        .values("person_id")
    )
    rows = []
    for person in Person.objects.filter(id__in=at_plant).exclude(status="exited").order_by("employee_code"):
        rows.append(_gratuity_for(person, on, r))
    return {"rows": rows, "total": sum((x["amount"] for x in rows), ZERO)}


def variance(run: PayrollRun) -> dict:
    """Whose net pay differs from the previous month's run for the same plant, including joiners and leavers."""
    start, _ = month_days(run.year, run.month)
    year, month = (start.year - 1, 12) if start.month == 1 else (start.year, start.month - 1)
    before_run = PayrollRun.objects.filter(plant=run.plant, year=year, month=month).first()
    if before_run is None:
        return {"previous": None, "rows": []}
    now = {s.person_id: s for s in run.payslips.select_related("person")}
    before = {s.person_id: s for s in before_run.payslips.select_related("person")}
    rows = []
    for person_id in now.keys() | before.keys():
        new, old = now.get(person_id), before.get(person_id)
        was, is_now = old.net if old else ZERO, new.net if new else ZERO
        if was != is_now or new is None or old is None:
            rows.append({"person": (new or old).person, "before": was, "now": is_now, "change": is_now - was})
    rows.sort(key=lambda x: x["person"].employee_code)
    return {"previous": {"year": year, "month": month}, "rows": rows}


def settlement(person, on: date) -> dict:
    """What to settle with someone leaving on `on`: gratuity, loans still owed and leave not taken. The figures
    are shown for HR to decide on; nothing is paid from here."""
    gratuity_owed = None
    rule = rule_for("gratuity", on)
    if rule is not None:
        gratuity_owed = _gratuity_for(person, on, {k: Decimal(str(v)) for k, v in rule.rules.items()})
    repaid = recovered(person)
    loans = sum(
        (
            max(x.amount - repaid.get(str(x.id), ZERO), ZERO)
            for x in Loan.objects.filter(person=person, status=Loan.Status.ACTIVE)
        ),
        ZERO,
    )
    leave = []
    for leave_type in LeaveType.objects.filter(is_active=True, annual_days__isnull=False).order_by("code"):
        left = leave_services.balance(person, leave_type, on.year, on=on)["remaining"]
        leave.append({"code": leave_type.code, "name": leave_type.name, "days": left})
    held = (
        AssetIssue.objects.filter(person=person, returned_on__isnull=True)
        .select_related("asset")
        .order_by("asset__tag")
    )
    assets = [{"tag": i.asset.tag, "kind": i.asset.kind, "make_model": i.asset.make_model} for i in held]
    return {"gratuity": gratuity_owed, "loans": loans, "leave": leave, "assets": assets}


def tax_statement(person, year: int) -> dict:
    """One person's pay and tax for the financial year that starts in April `year`, from approved payslips only."""
    slips = (
        Payslip.objects.filter(person=person, run__status=PayrollRun.Status.APPROVED)
        .filter(Q(run__year=year, run__month__gte=4) | Q(run__year=year + 1, run__month__lte=3))
        .select_related("run")
        .prefetch_related("lines")
        .order_by("run__year", "run__month")
    )
    months = []
    totals = {"gross": ZERO, "pf": ZERO, "tds": ZERO, "deductions": ZERO, "net": ZERO}
    for s in slips:
        pf = sum((x.amount for x in s.lines.all() if x.code == "PF" and x.kind == "deduction"), ZERO)
        tds = Decimal(s.snapshot.get("tds") or "0")
        months.append(
            {
                "year": s.run.year,
                "month": s.run.month,
                "gross": s.gross,
                "pf": pf,
                "tds": tds,
                "deductions": s.deductions,
                "net": s.net,
            }
        )
        for key, value in (("gross", s.gross), ("pf", pf), ("tds", tds), ("deductions", s.deductions), ("net", s.net)):
            totals[key] += value
    return {"financial_year": f"{year}-{(year + 1) % 100:02d}", "months": months, "totals": totals}


def run_check(run: PayrollRun) -> dict:
    """What would go wrong or be missed if this run were built now. 'stop' holds the run up; 'warn' does not."""
    from apps.attendance.models import Regularisation
    from apps.leave.models import LeaveRequest

    from .services import paid_days, rule_for

    start, end = month_days(run.year, run.month)
    people = Person.objects.filter(
        id__in=Employment.objects.filter(plant=run.plant, valid_from__lt=end)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=start))
        .values("person_id")
    ).order_by("employee_code")
    no_salary, unsettled, no_bank, working = [], [], [], []
    banked = set(PersonBankAccount.objects.filter(is_primary=True).values_list("person_id", flat=True))
    for person in people:
        days = paid_days(person, run.year, run.month, plant=run.plant)
        if days.employed == 0:
            continue
        working.append(person)
        if salary_on(person, days.last_employed) is None:
            no_salary.append(person.employee_code)
        elif days.unresolved:
            unsettled.append(person.employee_code)
        if person.id not in banked:
            no_bank.append(person.employee_code)
    ids = [p.id for p in working]
    codes_by_id = {p.id: p.employee_code for p in working}
    pending_leave = LeaveRequest.objects.filter(
        person_id__in=ids, status="pending", start_date__lt=end, end_date__gte=start
    ).values_list("person_id", flat=True)
    pending_fix = Regularisation.objects.filter(person_id__in=ids, status="pending", date__gte=start, date__lt=end)
    issues = []

    def add(code, level, text, people=()):
        if people:
            issues.append({"code": code, "level": level, "text": text, "people": sorted(set(people))})

    add("no_salary", "stop", "No salary is set, so these people would be left off the run.", no_salary)
    add(
        "unsettled_days",
        "stop",
        "Days with a missing punch or nothing recorded. Settle them in attendance first.",
        unsettled,
    )
    add("no_bank", "warn", "No primary bank account, so they are left off the bank file.", no_bank)
    add(
        "pending_leave",
        "warn",
        "Leave waiting for a decision this month. Unapproved leave is paid as worked or not.",
        [codes_by_id[i] for i in pending_leave],
    )
    add(
        "pending_correction",
        "warn",
        "Attendance corrections waiting for a decision this month.",
        [codes_by_id[r.person_id] for r in pending_fix],
    )
    for kind, label in (("pf", "Provident Fund"), ("esi", "ESI")):
        if rule_for(kind, start) is None:
            issues.append(
                {
                    "code": f"no_{kind}_rule",
                    "level": "warn",
                    "text": f"No {label} rule is in force for this month.",
                    "people": [],
                }
            )
    return {"ready": not any(i["level"] == "stop" for i in issues), "issues": issues, "employees": len(working)}
