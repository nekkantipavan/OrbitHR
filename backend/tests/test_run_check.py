"""A check of a draft payroll run before it is built: what would be missed, skipped or held up."""

from datetime import UTC, date, datetime

import pytest

from apps.leave.models import LeaveRequest, LeaveType
from apps.people.models import PersonBankAccount
from common.tenancy import tenant_context

from .conftest import logged_in_client
from .test_payroll_api import API, PF, component, new_run, present_all_january, set_salary, world  # noqa: F401

pytestmark = pytest.mark.django_db


def codes(check):
    return {i["code"]: i for i in check["issues"]}


def test_check_lists_what_is_missing_then_goes_quiet(acme, world):  # noqa: F811
    hr = logged_in_client(acme)
    run_id = new_run(hr, world).json()["id"]
    first = hr.get(f"{API}/payroll-runs/{run_id}/check").json()
    found = codes(first)
    assert first["ready"] is False
    assert found["no_salary"]["people"] == ["E1"] and found["no_salary"]["level"] == "stop"
    assert found["no_pf_rule"]["level"] == "warn"

    basic = component(hr).json()["id"]
    hr.post(f"{API}/statutory-rules", {"kind": "pf", "effective_from": "2020-01-01", "rules": PF}, format="json")
    set_salary(hr, world["person"], basic)
    second = codes(hr.get(f"{API}/payroll-runs/{run_id}/check").json())
    assert "no_salary" not in second and "no_pf_rule" not in second
    assert second["unsettled_days"]["people"] == ["E1"] and second["unsettled_days"]["level"] == "stop"
    assert second["no_bank"]["people"] == ["E1"] and second["no_bank"]["level"] == "warn"

    with tenant_context(acme.id):
        present_all_january(world["person"])
        PersonBankAccount.objects.create(
            person=world["person"],
            holder_name="Asha",
            bank_name="HDFC",
            account_number="1234567890",
            ifsc="HDFC0000001",
            is_primary=True,
        )
        lt = LeaveType.objects.create(code="CL", name="Casual", annual_days=12)
        LeaveRequest.objects.create(
            person=world["person"], leave_type=lt, start_date=date(2025, 1, 20), end_date=date(2025, 1, 20),
            days=1, status="pending", requested_by_id=world["person"].id,
        )  # fmt: skip
    third = hr.get(f"{API}/payroll-runs/{run_id}/check").json()
    assert set(codes(third)) == {"pending_leave", "no_esi_rule"} and third["ready"] is True  # only warnings are left
    assert codes(third)["pending_leave"]["people"] == ["E1"]


def test_check_needs_payroll_view(acme, world):  # noqa: F811
    from .conftest import make_user

    hr = logged_in_client(acme)
    run_id = new_run(hr, world).json()["id"]
    make_user(acme, "plain", roles=())
    assert logged_in_client(acme, "plain").get(f"{API}/payroll-runs/{run_id}/check").status_code == 403
    assert datetime(2025, 1, 1, tzinfo=UTC)
