"""Loans and advances are taken back from pay, a monthly instalment at a time, never below zero net pay."""

from datetime import date

import pytest

from apps.attendance.models import AttendanceDay
from apps.core.models import AuditLog
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_payroll_api import API, component, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db


def present(person, month, days):
    for n in range(1, days + 1):
        AttendanceDay.objects.create(person=person, date=date(2025, month, n), status="present")


@pytest.fixture
def paid(acme, world):  # noqa: F811
    hr, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    set_salary(hr, world["person"], component(hr).json()["id"])
    with tenant_context(acme.id):
        present(world["person"], 1, 31)
        present(world["person"], 2, 28)
        present(world["person"], 3, 31)
    return {**world, "hr": hr, "boss": boss, "url": f"{API}/people/{world['person'].id}/loans"}


def give(paid, amount="5000", instalment="3000", starts_on="2025-01-01"):
    body = {"amount": amount, "instalment": instalment, "starts_on": starts_on, "note": "Festival advance"}
    return paid["hr"].post(paid["url"], body, format="json")


def run_month(paid, month, approve=True):
    hr = paid["hr"]
    body = {"year": 2025, "month": month, "plant": str(paid["plant"].id)}
    run = hr.post(f"{API}/payroll-runs", body, format="json").json()["id"]
    hr.post(f"{API}/payroll-runs/{run}/generate", {}, format="json")
    if approve:
        assert paid["boss"].post(f"{API}/payroll-runs/{run}/approve").status_code == 200
    return run, hr.get(f"{API}/payroll-runs/{run}").json()["payslips"][0]


def test_a_loan_is_taken_back_until_it_is_repaid(acme, paid):
    assert give(paid).status_code == 201
    assert run_month(paid, 1)[1]["net"] == "9000.00"
    assert paid["hr"].get(paid["url"]).json()[0]["outstanding"] == "2000.00"
    assert run_month(paid, 2)[1]["net"] == "10000.00"  # only what is left
    assert run_month(paid, 3)[1]["net"] == "12000.00"
    row = paid["hr"].get(paid["url"]).json()[0]
    assert (row["recovered"], row["outstanding"], row["status"]) == ("5000.00", "0.00", "repaid")
    with tenant_context(acme.id):
        assert "5000" not in str(AuditLog.objects.get(action="payroll.loan.create").changes)


def test_rebuilding_a_draft_does_not_take_it_twice_and_start_month_is_respected(paid):
    give(paid, starts_on="2025-02-01")
    assert run_month(paid, 1)[1]["net"] == "12000.00"
    run, row = run_month(paid, 2, approve=False)
    paid["hr"].post(f"{API}/payroll-runs/{run}/generate", {}, format="json")
    assert paid["hr"].get(f"{API}/payroll-runs/{run}").json()["payslips"][0]["net"] == "9000.00"
    assert paid["hr"].get(paid["url"]).json()[0]["outstanding"] == "5000.00"  # a draft repays nothing yet


def test_pay_never_goes_below_zero(paid):
    give(paid, amount="50000", instalment="20000")
    row = run_month(paid, 1)[1]
    assert (row["deductions"], row["net"]) == ("12000.00", "0.00")
    assert paid["hr"].get(paid["url"]).json()[0]["outstanding"] == "38000.00"


def test_two_drafts_cannot_together_take_more_than_is_owed(paid):
    give(paid, amount="3000", instalment="3000")
    later, _ = run_month(paid, 2, approve=False)  # built first, before January existed
    run_month(paid, 1)
    refused = paid["boss"].post(f"{API}/payroll-runs/{later}/approve")
    assert refused.status_code == 400 and "again" in refused.json()["detail"]


def test_cancelling_stops_recovery_and_permissions_apply(acme, paid):
    loan = give(paid).json()
    assert paid["hr"].post(f"{API}/loans/{loan['id']}/cancel").json()["status"] == "cancelled"
    assert run_month(paid, 1)[1]["net"] == "12000.00"
    make_user(acme, "view", roles=("viewer",))
    viewer = logged_in_client(acme, "view")
    assert viewer.get(paid["url"]).status_code == 403
    assert viewer.post(f"{API}/loans/{loan['id']}/cancel").status_code == 403
    for bad in ({"amount": "0"}, {"instalment": "0"}, {"starts_on": "2025-01-15"}):
        assert give(paid, **bad).status_code == 400, bad
