"""Income tax is spread over the financial year, from slabs the company enters."""

import pytest

from apps.payroll import services
from common.tenancy import tenant_context

from .conftest import logged_in_client
from .test_loans import present
from .test_payroll_api import API, component, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db

RULES = {
    "slabs": [
        {"from": 0, "to": 400000, "rate": 0},
        {"from": 400000, "to": 800000, "rate": 5},
        {"from": 800000, "to": None, "rate": 10},
    ],
    "standard_deduction": 75000,
    "rebate_limit": 500000,
    "cess_rate": 4,
}


@pytest.mark.parametrize(
    "income,tax",
    [
        (400000, 0),
        (575000, 0),  # taxable 5,00,000: within the rebate limit
        (576000, 1040),  # just above it: never more than the amount above the limit, plus cess
        (1075000, 41600),  # taxable 10,00,000: 20,000 + 20,000, plus 4% cess
    ],
)
def test_annual_tax(income, tax):
    assert services.annual_tax(income, RULES) == tax


def test_tax_is_spread_over_the_months_left_in_the_financial_year(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    set_salary(hr, world["person"], component(hr).json()["id"], "100000")
    body = {"kind": "tds", "effective_from": "2024-04-01", "rules": RULES}
    assert hr.post(f"{API}/statutory-rules", body, format="json").status_code == 201
    bad = {**body, "effective_from": "2024-05-01", "rules": {**RULES, "slabs": RULES["slabs"][1:]}}
    assert hr.post(f"{API}/statutory-rules", bad, format="json").status_code == 400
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

    # January is the 10th month, so 3 are left: income 3,00,000 is below the first taxed slab
    assert [x for x in run_month(1)["lines"] if x["code"] == "TDS"] == []
    with tenant_context(acme.id):
        from apps.payroll.models import SalaryAssignment

        line = SalaryAssignment.objects.get().lines.get()
        line.amount = 500000
        line.save()
    # February: 1,00,000 already paid + 5,00,000 now + 5,00,000 in March = 11,00,000
    # taxable 10,25,000, tax 42,500 plus cess 44,200, over the 2 months left
    tds = [x for x in run_month(2)["lines"] if x["code"] == "TDS"]
    assert [x["amount"] for x in tds] == ["22100.00"]


SURCHARGE = {**RULES, "surcharge": [{"above": 5000000, "rate": 10}, {"above": 10000000, "rate": 15}]}


@pytest.mark.parametrize(
    "income,tax",
    [
        (5075000, 457600),  # exactly at the first threshold: no surcharge yet
        (6075000, 617760),  # 5,40,000 tax, 10% surcharge, 4% cess
        (5085000, 468000),  # just over: the extra tax is never more than the extra income
    ],
)
def test_surcharge_on_high_incomes(income, tax):
    assert services.annual_tax(income, SURCHARGE) == tax


def test_surcharge_lines_are_checked(acme, world):  # noqa: F811
    client = logged_in_client(acme)
    body = {"kind": "tds", "effective_from": "2024-04-01", "rules": {**RULES, "surcharge": [{"above": 1, "rate": 500}]}}
    assert client.post(f"{API}/statutory-rules", body, format="json").status_code == 400
    assert client.post(f"{API}/statutory-rules", {**body, "rules": SURCHARGE}, format="json").status_code == 201
