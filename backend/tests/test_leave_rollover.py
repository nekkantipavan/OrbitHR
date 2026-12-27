"""Year end: unused leave moves into the next year, up to the type's limit, and running it twice changes nothing."""

from datetime import date
from decimal import Decimal

import pytest

from apps.leave.models import LeaveRequest, LeaveType
from common.tenancy import tenant_context

from .test_self_service import API, world  # noqa: F401

pytestmark = pytest.mark.django_db


def balances(hr, person, year):
    rows = hr.get(f"{API}/people/{person.id}/leave-balances?year={year}").json()
    rows = rows["balances"] if isinstance(rows, dict) else rows
    return {r["leave_type"]["code"]: (r["quota"], r["remaining"]) for r in rows}


def test_unused_leave_is_carried_up_to_the_limit(acme, world):  # noqa: F811
    hr, asha, ravi = world["hr"], world["asha"], world["ravi"]
    with tenant_context(acme.id):
        LeaveType.objects.filter(pk=world["casual"].pk).update(carry_forward_max=Decimal("5"))
        LeaveRequest.objects.create(
            person=ravi,
            leave_type=world["casual"],
            start_date=date(2025, 3, 3),
            end_date=date(2025, 3, 14),
            days=Decimal("10"),
            status="approved",
            requested_by_id=world["hr_user"].id,
        )
    run = hr.post(f"{API}/leave-rollover", {"year": 2025}, format="json")
    assert run.status_code == 200 and run.json() == {"year": 2025, "credited": 2}
    assert balances(hr, asha, 2026)["CL"] == ("17.0", "17.0")  # 5 of the 12 unused
    assert balances(hr, ravi, 2026)["CL"] == ("14.0", "14.0")  # only 2 were left
    hr.post(f"{API}/leave-rollover", {"year": 2025}, format="json")
    assert balances(hr, asha, 2026)["CL"] == ("17.0", "17.0")
    assert hr.post(f"{API}/leave-rollover", {"year": 2090}, format="json").status_code == 400


def test_only_company_wide_leave_managers_can_run_it(acme, world):  # noqa: F811
    from .conftest import logged_in_client, make_user

    make_user(acme, "viewer", roles=("viewer",))
    r = logged_in_client(acme, "viewer").post(f"{API}/leave-rollover", {"year": 2025}, format="json")
    assert r.status_code == 403
