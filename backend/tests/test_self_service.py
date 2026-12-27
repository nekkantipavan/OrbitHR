"""A login can be linked to an employee, and then that employee sees and requests their own leave."""

from datetime import date, time
from decimal import Decimal

import pytest

from apps.leave.models import LeaveType
from apps.people.models import Employment, Person
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    hr_user = make_user(acme)
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        asha = Person.objects.create(employee_code="E1", first_name="Asha")
        ravi = Person.objects.create(employee_code="E2", first_name="Ravi")
        for p in (asha, ravi):
            Employment.objects.create(
                person=p, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
            )
        casual = LeaveType.objects.create(code="CL", name="Casual", annual_days=Decimal("12"))
    staff = make_user(acme, "asha", roles=())
    return {
        "hr": logged_in_client(acme),
        "hr_user": hr_user,
        "asha": asha,
        "ravi": ravi,
        "staff": staff,
        "casual": casual,
    }


def test_hr_links_a_login_to_an_employee_and_it_shows_on_me(acme, world):
    hr, asha, staff = world["hr"], world["asha"], world["staff"]
    assert hr.put(f"{API}/people/{asha.id}/login", {"user": str(staff.id)}, format="json").status_code == 200
    me = logged_in_client(acme, "asha").get(f"{API}/auth/me").json()
    assert me["person_id"] == str(asha.id)
    # one login per employee, one employee per login
    again = hr.put(f"{API}/people/{world['ravi'].id}/login", {"user": str(staff.id)}, format="json")
    assert again.status_code == 400
    assert hr.put(f"{API}/people/{asha.id}/login", {"user": None}, format="json").status_code == 200
    assert logged_in_client(acme, "asha").get(f"{API}/auth/me").json()["person_id"] is None


def test_only_those_who_manage_access_can_link(acme, world):
    make_user(acme, "viewer", roles=("viewer",))
    viewer = logged_in_client(acme, "viewer")
    r = viewer.put(f"{API}/people/{world['asha'].id}/login", {"user": str(world["staff"].id)}, format="json")
    assert r.status_code == 403


def test_an_employee_sees_and_requests_only_their_own_leave(acme, world):
    hr, asha, staff = world["hr"], world["asha"], world["staff"]
    hr.put(f"{API}/people/{asha.id}/login", {"user": str(staff.id)}, format="json")
    mine = logged_in_client(acme, "asha")
    assert mine.get(f"{API}/me/leave").json()["balances"][0]["remaining"] == "12.0"
    made = mine.post(
        f"{API}/me/leave",
        {"leave_type": str(world["casual"].id), "start_date": "2025-01-06", "end_date": "2025-01-07", "reason": "Trip"},
        format="json",
    )
    assert made.status_code == 201 and made.json()["status"] == "pending"
    assert [r["start_date"] for r in mine.get(f"{API}/me/leave").json()["requests"]] == ["2025-01-06"]
    # the person on the request is the logged-in employee, whatever else is sent
    other = mine.post(
        f"{API}/me/leave",
        {"person": str(world["ravi"].id), "leave_type": str(world["casual"].id), "start_date": "2025-02-03",
         "end_date": "2025-02-03"},
        format="json",
    )  # fmt: skip
    assert other.json()["person"]["employee_code"] == "E1"
    # and they cannot approve their own leave
    assert (
        mine.post(
            f"{API}/leave-requests/{made.json()['id']}/decide", {"decision": "approve"}, format="json"
        ).status_code
        == 403
    )
    assert [r["person"]["employee_code"] for r in hr.get(f"{API}/leave-requests").json()] == ["E1", "E1"]


def test_a_login_with_no_employee_has_no_self_service(acme, world):
    mine = logged_in_client(acme, "asha")
    assert mine.get(f"{API}/me/leave").status_code == 404
