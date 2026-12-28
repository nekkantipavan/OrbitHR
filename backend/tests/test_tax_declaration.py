"""Old-regime tax: staff choose a regime for the year and declare investments; the old slabs and the limit for each
section are a dated rule the company enters, so nothing about tax rates or limits is in the code."""

import pytest

from apps.accounts.models import User
from apps.payroll import services
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_loans import present
from .test_payroll_api import API, component, set_salary, world  # noqa: F401
from .test_tds import RULES

pytestmark = pytest.mark.django_db

OLD = {
    "slabs": [
        {"from": 0, "to": 250000, "rate": 0},
        {"from": 250000, "to": 500000, "rate": 5},
        {"from": 500000, "to": 1000000, "rate": 20},
        {"from": 1000000, "to": None, "rate": 30},
    ],
    "standard_deduction": 50000,
    "rebate_limit": 0,
    "cess_rate": 4,
    "deduction_limits": {"80C": 150000, "80D": 25000},
}


def test_deductions_reduce_the_income_before_the_slabs():
    assert services.annual_tax(1100000, OLD, deductions=150000) == 96200  # taxable 9,00,000
    assert services.annual_tax(1075000, RULES) == 41600  # the new regime is as before


def test_the_old_regime_rule_is_checked(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    body = {"kind": "tds_old", "effective_from": "2024-04-01", "rules": OLD}
    assert hr.post(f"{API}/statutory-rules", body, format="json").status_code == 201
    for bad in (
        {**OLD, "deduction_limits": {"80C": -1}},
        {**OLD, "deduction_limits": {"80C": "lots"}},
        {**OLD, "deduction_limits": []},
        {k: v for k, v in OLD.items() if k != "slabs"},
    ):
        again = {**body, "effective_from": "2025-04-01", "rules": bad}
        assert hr.post(f"{API}/statutory-rules", again, format="json").status_code == 400


@pytest.fixture
def staff(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    hr.post(f"{API}/statutory-rules", {"kind": "tds_old", "effective_from": "2024-04-01", "rules": OLD}, format="json")
    with tenant_context(acme.id):
        make_user(acme, "asha", roles=())
        make_user(acme, "other", roles=())
        User.objects.filter(username="asha").update(person_id=world["person"].id)
    return hr, logged_in_client(acme, "asha"), logged_in_client(acme, "other")


def test_an_employee_declares_for_a_year_within_the_sections_the_company_allows(acme, world, staff):  # noqa: F811
    hr, asha, other = staff
    empty = asha.get(f"{API}/me/tax-declaration?year=2024").json()
    assert (
        empty["regime"] == "new" and empty["deductions"] == {} and empty["limits"] == {"80C": "150000", "80D": "25000"}
    )
    body = {"regime": "old", "deductions": {"80C": "200000", "80D": "10000"}}
    saved = asha.put(f"{API}/me/tax-declaration?year=2024", body, format="json")
    assert saved.status_code == 200, saved.content
    got = asha.get(f"{API}/me/tax-declaration?year=2024").json()
    assert got["regime"] == "old" and got["counted"] == "160000.00"  # 80C is held to its limit
    assert (
        asha.put(f"{API}/me/tax-declaration?year=2024", {**body, "deductions": {"80Z": "1"}}, format="json").status_code
        == 400
    )
    assert asha.put(f"{API}/me/tax-declaration?year=2024", {"regime": "mixed"}, format="json").status_code == 400
    assert (
        asha.put(
            f"{API}/me/tax-declaration?year=2024", {"regime": "old", "deductions": {"80C": "-5"}}, format="json"
        ).status_code
        == 400
    )
    assert asha.get(f"{API}/me/tax-declaration").status_code == 400  # needs a year
    assert other.get(f"{API}/me/tax-declaration?year=2024").status_code == 404  # login not linked to a person
    pid = world["person"].id
    assert hr.get(f"{API}/people/{pid}/tax-declaration?year=2024").json()["regime"] == "old"
    assert asha.get(f"{API}/people/{pid}/tax-declaration?year=2024").status_code == 403


def test_tds_uses_the_declared_regime(acme, world, staff):  # noqa: F811
    hr, asha, _ = staff
    boss = logged_in_client(acme, "boss")
    set_salary(hr, world["person"], component(hr).json()["id"], "100000")
    hr.post(f"{API}/statutory-rules", {"kind": "tds", "effective_from": "2024-04-01", "rules": RULES}, format="json")
    asha.put(f"{API}/me/tax-declaration?year=2024", {"regime": "old", "deductions": {"80C": "200000"}}, format="json")
    with tenant_context(acme.id):
        present(world["person"], 1, 31)
        present(world["person"], 2, 28)

    def run_month(month):
        data = {"year": 2025, "month": month, "plant": str(world["plant"].id)}
        run = hr.post(f"{API}/payroll-runs", data, format="json").json()["id"]
        hr.post(f"{API}/payroll-runs/{run}/generate", {}, format="json")
        boss.post(f"{API}/payroll-runs/{run}/approve")
        row = hr.get(f"{API}/payroll-runs/{run}").json()["payslips"][0]
        return hr.get(f"{API}/payslips/{row['id']}").json()

    run_month(1)
    with tenant_context(acme.id):
        from apps.payroll.models import SalaryAssignment

        line = SalaryAssignment.objects.get().lines.get()
        line.amount = 500000
        line.save()
    # income 11,00,000; old regime: less 1,50,000 (limit) and 50,000 standard = 9,00,000; tax 92,500 + cess = 96,200
    tds = [x for x in run_month(2)["lines"] if x["code"] == "TDS"]
    assert [x["amount"] for x in tds] == ["48100.00"]  # over the 2 months left
