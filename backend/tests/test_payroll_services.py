from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.db import IntegrityError, transaction

from apps.attendance.models import AttendanceDay
from apps.leave import services as leave
from apps.leave.models import LeaveType
from apps.payroll import services
from apps.payroll.models import PayComponent, Payslip, StatutoryRule
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db

JAN = date(2025, 1, 1)
MAKER, BOSS, OTHER = uuid4(), uuid4(), uuid4()

# Rates below are test data. A real company enters its own rule versions.
PF = {"wage_ceiling": 15000, "employee_rate": "12", "employer_rate": "12", "eps_rate": "8.33"}
ESI = {"wage_threshold": 21000, "employee_rate": "0.75", "employer_rate": "3.25"}
PT = {
    "slabs": [
        {"from": 0, "to": 15000, "amount": 0},
        {"from": 15000, "to": 20000, "amount": 150},
        {"from": 20000, "to": None, "amount": 200},
    ]
}


def money(payslip, code):
    line = payslip.lines.filter(code=code).first()
    return line.amount if line else None


@pytest.fixture
def world(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        basic = PayComponent.objects.create(code="BASIC", name="Basic", kind="earning", pf_wage=True, esi_wage=True)
        hra = PayComponent.objects.create(code="HRA", name="House rent allowance", kind="earning", esi_wage=True)
        canteen = PayComponent.objects.create(code="CANTEEN", name="Canteen", kind="deduction", prorate=False)
        StatutoryRule.objects.create(kind="pf", effective_from=date(2020, 1, 1), rules=PF)
        StatutoryRule.objects.create(kind="esi", effective_from=date(2020, 1, 1), rules=ESI)
        StatutoryRule.objects.create(kind="pt", state="Telangana", effective_from=date(2020, 1, 1), rules=PT)
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1)
        )
    return {
        "plant": plant,
        "person": person,
        "basic": basic,
        "hra": hra,
        "canteen": canteen,
        "designation": designation,
        "dept": dept,
    }


def pay(w, basic=12000, hra=4000, **flags):
    services.assign_salary(
        person=w["person"], valid_from=date(2024, 1, 1), lines=[(w["basic"], basic), (w["hra"], hra)], **flags
    )


def fill_month(person, overrides=None):
    """Every day of January 2025 present, except the days named in `overrides` ({day_number: status})."""
    for n in range(1, 32):
        AttendanceDay.objects.update_or_create(
            person=person, date=JAN.replace(day=n), defaults={"status": (overrides or {}).get(n, "present")}
        )


def run_for(w, **kw):
    run = services.create_run(year=2025, month=1, plant=w["plant"], created_by=MAKER)
    return run, services.generate(run, **kw)


def slip(run, person):
    return Payslip.objects.get(run=run, person=person)


def test_full_month_pay_with_pf_esi_and_professional_tax(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"])
        run, summary = run_for(world)
        s = slip(run, world["person"])
    assert summary["payslips"] == 1
    assert (s.paid_days, s.lop_days) == (Decimal("31.0"), Decimal("0.0"))
    assert s.gross == Decimal("16000")
    with tenant_context(acme.id):
        assert money(s, "BASIC") == Decimal("12000")
        assert money(s, "PF_EE") == Decimal("1440")
        assert money(s, "ESI_EE") == Decimal("120")
        assert money(s, "PT") == Decimal("150")
        assert money(s, "PF_ER") == Decimal("1440")
        assert money(s, "ESI_ER") == Decimal("520")
    assert s.deductions == Decimal("1710")
    assert s.net == Decimal("14290")
    assert s.employer_cost == Decimal("1960")


def test_unpaid_days_cut_earnings_and_statutory_follow_the_earned_wage(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"], {5: "absent", 6: "absent", 7: "absent"})
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert (s.paid_days, s.lop_days) == (Decimal("28.0"), Decimal("3.0"))
        assert money(s, "BASIC") == Decimal("10839")  # 12000 x 28 / 31
        assert money(s, "HRA") == Decimal("3613")
        assert s.gross == Decimal("14452")
        assert money(s, "PF_EE") == Decimal("1301")  # 12% of 10839, rounded half up
        assert money(s, "ESI_EE") == Decimal("109")  # ESI rounds up to the next rupee
        assert money(s, "ESI_ER") == Decimal("470")
        assert money(s, "PT") is None  # earned wage under the first slab's top


def test_half_day_paid_and_unpaid_leave_holiday_and_weekly_off(acme, world):
    with tenant_context(acme.id):
        pay(world)
        casual = LeaveType.objects.create(code="CL", name="Casual", is_paid=True)
        unpaid = LeaveType.objects.create(code="LOP", name="Loss of pay", is_paid=False)
        for start, kind in ((date(2025, 1, 8), casual), (date(2025, 1, 9), unpaid)):
            req = leave.request_leave(
                person=world["person"],
                leave_type=kind,
                start=start,
                end=start,
                half_day=False,
                reason="",
                requested_by=MAKER,
            )
            leave.decide(req, decided_by=BOSS, approve=True, note="")
        fill_month(world["person"], {4: "half_day", 8: "leave", 9: "leave", 12: "holiday", 13: "off"})
        paid = services.paid_days(world["person"], 2025, 1)
    assert paid.paid == Decimal("29.5")  # 31 less half a day, less the unpaid leave day
    assert paid.lop == Decimal("1.5")
    assert paid.unresolved == []


def test_missing_punch_and_unmarked_days_stop_the_run_unless_allowed(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"], {10: "missing_punch"})
        AttendanceDay.objects.filter(person=world["person"], date=date(2025, 1, 31)).delete()
        run = services.create_run(year=2025, month=1, plant=world["plant"], created_by=MAKER)
        with pytest.raises(services.PayrollRuleError, match="E1"):
            services.generate(run)
        assert Payslip.objects.count() == 0
        summary = services.generate(run, allow_unresolved=True)
        s = slip(run, world["person"])
        assert s.lop_days == Decimal("2.0")
        assert summary["unresolved"] == 1
        assert s.snapshot["unresolved_days"] == ["2025-01-10", "2025-01-31"]


def test_joining_mid_month_pays_only_the_days_employed(acme, world):
    with tenant_context(acme.id):
        Employment.objects.all().delete()
        Employment.objects.create(
            person=world["person"],
            designation=world["designation"],
            plant=world["plant"],
            org_unit=world["dept"],
            valid_from=date(2025, 1, 16),
        )
        services.assign_salary(
            person=world["person"],
            valid_from=date(2025, 1, 16),
            lines=[(world["basic"], 12000), (world["hra"], 4000)],
        )
        for n in range(16, 32):
            AttendanceDay.objects.create(person=world["person"], date=JAN.replace(day=n), status="present")
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert (s.paid_days, s.lop_days) == (Decimal("16.0"), Decimal("0.0"))
        assert money(s, "BASIC") == Decimal("6194")  # 12000 x 16 / 31


def test_pf_wage_is_capped_and_esi_stops_above_its_threshold(acme, world):
    with tenant_context(acme.id):
        pay(world, basic=30000, hra=10000)
        fill_month(world["person"])
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert money(s, "PF_EE") == Decimal("1800")  # 12% of the 15000 ceiling
        assert money(s, "ESI_EE") is None
        assert money(s, "PT") == Decimal("200")
        assert s.snapshot["esi_eligible"] is False


def test_person_can_be_opted_out_of_pf_and_esi(acme, world):
    with tenant_context(acme.id):
        pay(world, pf_applicable=False, esi_applicable=False)
        fill_month(world["person"])
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert money(s, "PF_EE") is None and money(s, "ESI_EE") is None
        assert s.net == Decimal("15850")


def test_no_professional_tax_rule_for_the_state_gives_no_line_and_a_warning(acme, world):
    with tenant_context(acme.id):
        StatutoryRule.objects.filter(kind="pt").delete()
        pay(world)
        fill_month(world["person"])
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert money(s, "PT") is None
        assert any("Professional Tax" in w for w in s.snapshot["warnings"])


def test_the_rule_version_in_force_for_the_month_is_used(acme, world):
    with tenant_context(acme.id):
        StatutoryRule.objects.create(kind="pf", effective_from=date(2025, 2, 1), rules={**PF, "employee_rate": "10"})
        pay(world)
        fill_month(world["person"])
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert money(s, "PF_EE") == Decimal("1440")  # January still uses the 12% version
        assert s.snapshot["rules"]["pf"] == "2020-01-01"


def test_fixed_deduction_is_not_prorated(acme, world):
    with tenant_context(acme.id):
        pay(world)
        services.assign_salary(
            person=world["person"],
            valid_from=date(2025, 1, 1),
            lines=[(world["basic"], 12000), (world["hra"], 4000), (world["canteen"], 500)],
        )
        fill_month(world["person"], {5: "absent"})
        run, _ = run_for(world)
        s = slip(run, world["person"])
        assert money(s, "CANTEEN") == Decimal("500")


def test_people_without_a_salary_are_skipped_and_reported(acme, world):
    with tenant_context(acme.id):
        fill_month(world["person"])
        run, summary = run_for(world)
    assert summary["payslips"] == 0
    assert summary["no_salary"] == ["E1"]


def test_generating_again_replaces_the_payslips(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"])
        run, _ = run_for(world)
        services.generate(run)
        assert Payslip.objects.filter(run=run).count() == 1


def test_approval_needs_a_second_person_and_freezes_the_run(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"])
        run, _ = run_for(world)
        with pytest.raises(services.PayrollForbidden):
            services.approve(run, approved_by=MAKER)
        services.approve(run, approved_by=BOSS)
        run.refresh_from_db()
        assert run.status == "approved" and run.approved_by_id == BOSS
        with pytest.raises(services.PayrollRuleError):
            services.generate(run)
        with pytest.raises(services.PayrollRuleError):
            services.approve(run, approved_by=OTHER)


def test_an_empty_run_cannot_be_approved(acme, world):
    with tenant_context(acme.id):
        run = services.create_run(year=2025, month=1, plant=world["plant"], created_by=MAKER)
        with pytest.raises(services.PayrollRuleError):
            services.approve(run, approved_by=BOSS)


def test_one_run_per_plant_and_month(acme, world):
    with tenant_context(acme.id):
        services.create_run(year=2025, month=1, plant=world["plant"], created_by=MAKER)
        with pytest.raises(services.PayrollRuleError):
            services.create_run(year=2025, month=1, plant=world["plant"], created_by=MAKER)


def test_salary_revisions_close_the_previous_period_and_never_overlap(acme, world):
    with tenant_context(acme.id):
        first = services.assign_salary(
            person=world["person"], valid_from=date(2024, 1, 1), lines=[(world["basic"], 10000)]
        )
        second = services.assign_salary(
            person=world["person"], valid_from=date(2024, 7, 1), lines=[(world["basic"], 11000)]
        )
        first.refresh_from_db()
        assert first.valid_to == date(2024, 7, 1) and second.valid_to is None
        assert services.salary_on(world["person"], date(2024, 6, 30)).id == first.id
        assert services.salary_on(world["person"], date(2024, 7, 1)).id == second.id
        with pytest.raises(services.PayrollRuleError):
            services.assign_salary(person=world["person"], valid_from=date(2024, 3, 1), lines=[(world["basic"], 1)])


def test_rule_versions_must_start_on_the_first_of_a_month_and_are_unique(acme, world):
    with tenant_context(acme.id):
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="pf", state="", effective_from=date(2025, 2, 15), rules=PF)
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="pf", state="", effective_from=date(2020, 1, 1), rules=PF)
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="pf", state="", effective_from=date(2025, 2, 1), rules={"wage_ceiling": 15000})
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="pt", state="", effective_from=date(2025, 2, 1), rules=PT)  # PT needs a state
        rule = services.add_rule(kind="pf", state="", effective_from=date(2025, 2, 1), rules=PF)
        assert rule.effective_from == date(2025, 2, 1)


def test_the_database_refuses_overlapping_salary_periods(acme, world):
    from apps.payroll.models import SalaryAssignment

    with tenant_context(acme.id):
        SalaryAssignment.objects.create(person=world["person"], valid_from=date(2024, 1, 1))
        with pytest.raises(IntegrityError), transaction.atomic():
            SalaryAssignment.objects.create(person=world["person"], valid_from=date(2024, 1, 1) + timedelta(days=10))


OT = {"multiplier": "2", "days_divisor": 26, "hours_per_day": 8}


def overtime(person, minutes_by_day):
    for n, minutes in minutes_by_day.items():
        AttendanceDay.objects.filter(person=person, date=JAN.replace(day=n)).update(overtime_minutes=minutes)


def test_overtime_is_paid_at_the_rule_multiple_of_the_hourly_wage(acme, world):
    with tenant_context(acme.id):
        pay(world)  # PF wage (basic) 12000
        StatutoryRule.objects.create(kind="ot", effective_from=date(2020, 1, 1), rules=OT)
        fill_month(world["person"])
        overtime(world["person"], {3: 90, 10: 150})  # 240 minutes = 4 hours
        run, summary = run_for(world)
        s = slip(run, world["person"])
        # 12000 / 26 / 8 = 57.6923 an hour, x2 x4 hours = 461.54 -> 462
        assert money(s, "OT") == Decimal("462")
        assert s.gross == Decimal("16462")
        assert s.snapshot["overtime"] == {"minutes": 240, "hours": "4.00", "rate": "115.38"}
        assert s.snapshot["rules"]["ot"] == "2020-01-01"
        # overtime is earned wage for ESI, but not PF wage
        assert money(s, "PF_EE") == Decimal("1440")


def test_no_overtime_rule_means_no_pay_and_a_warning_only_when_there_was_overtime(acme, world):
    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"])
        run, summary = run_for(world)
        assert "ot" not in summary["missing_rules"]
        assert money(slip(run, world["person"]), "OT") is None
        assert slip(run, world["person"]).snapshot["warnings"] == []
        overtime(world["person"], {3: 120})
        services.generate(run)
        s = Payslip.objects.get(run=run, person=world["person"])
        assert money(s, "OT") is None
        assert any("Overtime" in w for w in s.snapshot["warnings"])


def test_overtime_rule_needs_its_numbers_and_has_no_state(acme, world):
    with tenant_context(acme.id):
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="ot", state="", effective_from=JAN, rules={"multiplier": "2"})
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="ot", state="", effective_from=JAN, rules={**OT, "hours_per_day": 0})
        with pytest.raises(services.PayrollRuleError):
            services.add_rule(kind="ot", state="Telangana", effective_from=JAN, rules=OT)
        assert services.add_rule(kind="ot", state="", effective_from=JAN, rules=OT).kind == "ot"


def test_payslip_pdf_holds_the_figures_and_names(acme, world):
    from io import BytesIO

    from pypdf import PdfReader

    from apps.payroll import pdf

    with tenant_context(acme.id):
        pay(world)
        fill_month(world["person"])
        run, _ = run_for(world)
        s = slip(run, world["person"])
        data = pdf.payslip_pdf([s])
        text = PdfReader(BytesIO(data)).pages[0].extract_text()
        assert "Payslip" in text and "January 2025" in text
        assert "E1" in text and "Asha" in text and "Main Plant" in text
        assert "16,000" in text  # gross (Indian grouping 16,000)
        assert "Net pay" in text
        assert len(PdfReader(BytesIO(pdf.payslip_pdf([s, s]))).pages) == 2
