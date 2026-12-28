"""A year's pay and tax for one person, from approved payslips only: HR's view and the employee's own."""

import pytest

from apps.accounts.models import User
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_payroll_api import API, PF, component, new_run, present_all_january, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_statement_counts_approved_months_only_and_the_employee_sees_their_own(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    basic = component(hr).json()["id"]
    hr.post(f"{API}/statutory-rules", {"kind": "pf", "effective_from": "2020-01-01", "rules": PF}, format="json")
    set_salary(hr, world["person"], basic)
    with tenant_context(acme.id):
        present_all_january(world["person"])
        make_user(acme, "asha", roles=())
        make_user(acme, "other", roles=())
        User.objects.filter(username="asha").update(person_id=world["person"].id)
    pid = world["person"].id
    asha, other = logged_in_client(acme, "asha"), logged_in_client(acme, "other")

    run_id = new_run(hr, world).json()["id"]
    hr.post(f"{API}/payroll-runs/{run_id}/generate", {}, format="json")
    empty = hr.get(f"{API}/people/{pid}/tax-statement?year=2024").json()
    assert empty["months"] == [] and empty["totals"]["gross"] == "0.00"  # draft run does not count

    assert boss.post(f"{API}/payroll-runs/{run_id}/approve").status_code == 200
    data = hr.get(f"{API}/people/{pid}/tax-statement?year=2024").json()  # January 2025 is in FY 2024-25
    assert data["financial_year"] == "2024-25"
    assert [(m["year"], m["month"]) for m in data["months"]] == [(2025, 1)]
    row = data["months"][0]
    assert row["net"] == "10560.00" and data["totals"]["net"] == "10560.00"
    assert data["totals"]["tds"] == "0.00" and "not the official Form 16" in data["note"]
    assert hr.get(f"{API}/people/{pid}/tax-statement?year=2023").json()["months"] == []

    mine = asha.get(f"{API}/me/tax-statement?year=2024").json()
    assert mine["totals"]["net"] == "10560.00"
    assert other.get(f"{API}/me/tax-statement?year=2024").status_code == 404
    assert hr.get(f"{API}/people/{pid}/tax-statement").status_code == 400
    assert asha.get(f"{API}/people/{pid}/tax-statement?year=2024").status_code == 403
