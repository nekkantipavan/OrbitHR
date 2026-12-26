"""Bonus, gratuity and month-to-month variance are worked out from saved pay, with rates the company enters."""

from datetime import date

import pytest

from apps.people.models import Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_loans import present
from .test_payroll_api import API, component, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db

BONUS = {"rate": "8.33", "eligibility_wage": 21000, "calculation_ceiling": 7000, "min_days": 30}
GRATUITY = {"days_per_year": 15, "month_days": 26, "min_years": 5, "cap": 2000000}


@pytest.fixture
def paid(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    set_salary(hr, world["person"], component(hr).json()["id"])
    with tenant_context(acme.id):
        present(world["person"], 1, 31)
        present(world["person"], 2, 28)
    return {**world, "hr": hr, "boss": boss}


def rule(client, kind, rules):
    body = {"kind": kind, "effective_from": "2020-01-01", "rules": rules}
    return client.post(f"{API}/statutory-rules", body, format="json")


def run_month(paid, month, approve=True):
    hr = paid["hr"]
    body = {"year": 2025, "month": month, "plant": str(paid["plant"].id)}
    run = hr.post(f"{API}/payroll-runs", body, format="json").json()["id"]
    hr.post(f"{API}/payroll-runs/{run}/generate", {}, format="json")
    if approve:
        paid["boss"].post(f"{API}/payroll-runs/{run}/approve")
    return run


def test_bonus_for_a_financial_year_comes_from_approved_pay_capped_at_the_ceiling(paid):
    hr = paid["hr"]
    url = f"{API}/payroll-reports/bonus?plant={paid['plant'].id}&year=2024"  # April 2024 to March 2025
    assert hr.get(url).status_code == 400  # no rule yet
    assert rule(hr, "bonus", BONUS).status_code == 201
    run_month(paid, 1)
    run_month(paid, 2, approve=False)  # a draft does not count
    report = hr.get(url).json()
    assert report["rows"] == [
        {"employee_code": "E1", "name": "Asha", "days": "31.0", "wage": "7000.00", "bonus": "583.00"}
    ]
    assert report["total"] == "583.00"


def test_gratuity_needs_the_minimum_service_and_rounds_long_part_years_up(acme, paid):
    hr = paid["hr"]
    url = f"{API}/payroll-reports/gratuity?plant={paid['plant'].id}&on=2030-08-01"
    assert hr.get(url).status_code == 400
    assert rule(hr, "gratuity", GRATUITY).status_code == 201
    with tenant_context(acme.id):
        Person.objects.filter(pk=paid["person"].pk).update(joined_on=date(2024, 1, 1))
    row = hr.get(url).json()["rows"][0]
    # 6 years 7 months counts as 7: 12000 x 15 / 26 x 7
    assert (row["years"], row["eligible"], row["amount"]) == (7, True, "48462.00")
    early = hr.get(url.replace("2030-08-01", "2027-01-01")).json()["rows"][0]
    assert (early["eligible"], early["amount"]) == (False, "0.00")


def test_variance_compares_a_run_with_the_month_before(acme, paid):
    first = run_month(paid, 1)
    second = run_month(paid, 2, approve=False)
    hr = paid["hr"]
    assert hr.get(f"{API}/payroll-runs/{first}/variance").json()["previous"] is None
    data = hr.get(f"{API}/payroll-runs/{second}/variance").json()
    assert data["previous"] == {"year": 2025, "month": 1} and data["rows"] == []
    set_salary(hr, paid["person"], hr.get(f"{API}/pay-components").json()[0]["id"], "13000", "2025-02-01")
    hr.post(f"{API}/payroll-runs/{second}/generate", {}, format="json")
    data = hr.get(f"{API}/payroll-runs/{second}/variance").json()
    assert data["rows"] == [
        {"employee_code": "E1", "name": "Asha", "before": "12000.00", "now": "13000.00", "change": "1000.00"}
    ]
    make_user(acme, "view", roles=("viewer",))
    viewer = logged_in_client(acme, "view")
    for url in (f"payroll-runs/{second}/variance", f"payroll-reports/gratuity?plant={paid['plant'].id}"):
        assert viewer.get(f"{API}/{url}").status_code == 403
