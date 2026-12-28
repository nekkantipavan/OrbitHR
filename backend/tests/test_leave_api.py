from datetime import date, time
from decimal import Decimal

import pytest

from apps.attendance import services as attendance
from apps.attendance.models import AttendanceDay
from apps.core.models import AuditLog
from apps.leave.models import Holiday, LeaveRequest, LeaveType
from apps.people.models import Employment, Person
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"


@pytest.fixture
def world(acme):
    make_user(acme)  # 'hr', an administrator
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
        )
        casual = LeaveType.objects.create(code="CL", name="Casual", annual_days=Decimal("12"))
    return {"plant": plant, "person": person, "casual": casual}


def body(w, **over):
    return {"person": str(w["person"].id), "leave_type": str(w["casual"].id), "start_date": "2025-01-06",
            "end_date": "2025-01-08", "half_day": False, "reason": "Family function", **over}  # fmt: skip


def test_leave_types_are_managed_in_the_app(acme, world):
    client = logged_in_client(acme)
    made = client.post(
        f"{API}/leave-types", {"code": "SL", "name": "Sick", "is_paid": True, "annual_days": "6"}, format="json"
    )
    assert made.status_code == 201 and made.json()["annual_days"] == "6.0"
    assert client.post(f"{API}/leave-types", {"code": "SL", "name": "Again"}, format="json").status_code == 400
    assert (
        client.post(f"{API}/leave-types", {"code": "X", "name": "Bad", "annual_days": "-1"}, format="json").status_code
        == 400
    )
    off = client.patch(f"{API}/leave-types/{made.json()['id']}", {"is_active": False}, format="json")
    assert off.json()["is_active"] is False
    assert (
        client.patch(f"{API}/leave-types/{made.json()['id']}", {"code": "ZZ"}, format="json").status_code == 400
    )  # code is fixed
    assert {t["code"] for t in client.get(f"{API}/leave-types").json()} == {"CL", "SL"}


def test_holidays_can_be_added_listed_and_removed_and_attendance_follows(acme, world):
    client = logged_in_client(acme)
    plant = str(world["plant"].id)
    with tenant_context(acme.id):
        attendance.process_date(date(2025, 1, 8))
    made = client.post(f"{API}/holidays", {"date": "2025-01-08", "name": "Founders day"}, format="json")
    assert made.status_code == 201 and made.json()["plant"] is None
    with tenant_context(acme.id):
        assert AttendanceDay.objects.get(person=world["person"], date=date(2025, 1, 8)).status == "holiday"
    assert client.post(f"{API}/holidays", {"date": "2025-01-08", "name": "Dup"}, format="json").status_code == 400
    assert (
        client.post(
            f"{API}/holidays", {"date": "2025-01-08", "name": "Plant one", "plant": plant}, format="json"
        ).status_code
        == 201
    )
    listed = client.get(f"{API}/holidays", {"year": 2025}).json()
    assert [h["name"] for h in listed] == ["Founders day", "Plant one"]
    assert client.get(f"{API}/holidays", {"year": 2024}).json() == []
    assert client.get(f"{API}/holidays", {"year": "x"}).status_code == 400
    assert client.delete(f"{API}/holidays/{made.json()['id']}").status_code == 204
    with tenant_context(acme.id):
        assert (
            AttendanceDay.objects.get(person=world["person"], date=date(2025, 1, 8)).status == "holiday"
        )  # the plant one remains
        actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"leave.holiday.create", "leave.holiday.delete"} <= actions


def test_a_request_is_made_for_a_person_and_shows_its_working_days_and_balance(acme, world):
    client = logged_in_client(acme)
    made = client.post(f"{API}/leave-requests", body(world), format="json")
    assert made.status_code == 201
    data = made.json()
    assert (data["status"], data["days"], data["person"]["employee_code"], data["leave_type"]["code"]) == (
        "pending",
        "3.0",
        "E1",
        "CL",
    )
    balances = client.get(f"{API}/people/{world['person'].id}/leave-balances", {"year": 2025}).json()
    assert balances == [{"leave_type": {"id": str(world["casual"].id), "code": "CL", "name": "Casual"},
                         "quota": "12.0", "used": "0.0", "pending": "3.0", "remaining": "9.0"}]  # fmt: skip


def test_rule_breaks_come_back_as_plain_messages(acme, world):
    client = logged_in_client(acme)
    r = client.post(f"{API}/leave-requests", body(world, start_date="2025-01-09", end_date="2025-01-07"), format="json")
    assert r.status_code == 400 and "after" in r.json()["detail"]
    assert client.post(f"{API}/leave-requests", body(world), format="json").status_code == 201
    again = client.post(f"{API}/leave-requests", body(world), format="json")
    assert again.status_code == 400 and "already" in again.json()["detail"]
    assert client.post(f"{API}/leave-requests", body(world, start_date="nope"), format="json").status_code == 400


def test_the_preview_counts_days_without_saving_anything(acme, world):
    client = logged_in_client(acme)
    with tenant_context(acme.id):
        Holiday.objects.create(date=date(2025, 1, 7), name="Fest")
    r = client.get(
        f"{API}/leave-requests/preview", {"person": str(world["person"].id), "start": "2025-01-06", "end": "2025-01-08"}
    )
    assert r.status_code == 200 and r.json() == {"days": "2.0", "year": 2025}
    with tenant_context(acme.id):
        assert LeaveRequest.objects.count() == 0


def test_a_second_person_approves_and_attendance_shows_leave(acme, world):
    make_user(acme, "boss")
    client, boss = logged_in_client(acme), logged_in_client(acme, "boss")
    req = client.post(f"{API}/leave-requests", body(world), format="json").json()["id"]
    assert client.post(f"{API}/leave-requests/{req}/decide", {"decision": "approve"}, format="json").status_code == 403
    done = boss.post(f"{API}/leave-requests/{req}/decide", {"decision": "approve", "note": "Enjoy"}, format="json")
    assert done.status_code == 200 and done.json()["status"] == "approved"
    with tenant_context(acme.id):
        attendance.process_date(date(2025, 1, 7))
        assert AttendanceDay.objects.get(person=world["person"], date=date(2025, 1, 7)).status == "leave"
        actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"leave.request.create", "leave.request.approve"} <= actions
    assert boss.post(f"{API}/leave-requests/{req}/decide", {"decision": "reject"}, format="json").status_code == 400
    assert boss.post(f"{API}/leave-requests/{req}/decide", {"decision": "maybe"}, format="json").status_code == 400


def test_a_request_can_be_cancelled_and_the_list_can_be_filtered(acme, world):
    client = logged_in_client(acme)
    req = client.post(f"{API}/leave-requests", body(world), format="json").json()["id"]
    assert len(client.get(f"{API}/leave-requests", {"status": "pending"}).json()) == 1
    cancelled = client.post(f"{API}/leave-requests/{req}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert client.get(f"{API}/leave-requests", {"status": "pending"}).json() == []
    assert len(client.get(f"{API}/leave-requests").json()) == 1
    assert client.post(f"{API}/leave-requests/{req}/cancel").status_code == 400
    assert client.get(f"{API}/leave-requests", {"person": str(world["person"].id)}).json()[0]["id"] == req


def test_a_viewer_can_look_but_not_change_anything(acme, world):
    make_user(acme, "viewer", roles=("viewer",))
    viewer = logged_in_client(acme, "viewer")
    assert viewer.get(f"{API}/leave-types").status_code == 200
    assert viewer.get(f"{API}/holidays", {"year": 2025}).status_code == 200
    assert viewer.get(f"{API}/leave-requests").status_code == 200
    assert viewer.get(f"{API}/people/{world['person'].id}/leave-balances").status_code == 200
    assert viewer.post(f"{API}/leave-requests", body(world), format="json").status_code == 403
    assert viewer.post(f"{API}/leave-types", {"code": "X", "name": "X"}, format="json").status_code == 403
    assert viewer.post(f"{API}/holidays", {"date": "2025-02-01", "name": "X"}, format="json").status_code == 403
    assert (
        viewer.post(
            f"{API}/leave-requests/{world['person'].id}/decide", {"decision": "approve"}, format="json"
        ).status_code
        == 403
    )


def test_nobody_sees_another_companys_leave(acme, globex, world):
    client = logged_in_client(acme)
    req = client.post(f"{API}/leave-requests", body(world), format="json").json()["id"]
    make_user(globex, "other")
    other = logged_in_client(globex, "other")
    assert other.get(f"{API}/leave-requests").json() == []
    assert other.get(f"{API}/leave-types").json() == []
    assert other.post(f"{API}/leave-requests/{req}/cancel").status_code == 404
    assert other.get(f"{API}/people/{world['person'].id}/leave-balances").status_code == 404
    make_user(acme, "nobody", roles=())
    assert logged_in_client(acme, "nobody").get(f"{API}/leave-requests").status_code == 403


def test_a_leave_request_prints_as_a_pdf_slip(acme, world):
    client = logged_in_client(acme)
    made = client.post(f"{API}/leave-requests", body(world), format="json").json()
    client.post(f"{API}/leave-requests/{made['id']}/decide", {"decision": "approve", "note": "Enjoy"}, format="json")
    got = client.get(f"{API}/leave-requests/{made['id']}/pdf")
    assert got.status_code == 200
    assert got["Content-Type"] == "application/pdf"
    assert got.content.startswith(b"%PDF")
    assert "leave-E1" in got["Content-Disposition"]


def test_the_leave_slip_needs_permission_and_a_real_request(acme, world):
    client = logged_in_client(acme)
    made = client.post(f"{API}/leave-requests", body(world), format="json").json()
    make_user(acme, "viewer1", roles=("posh_committee",))
    assert logged_in_client(acme, "viewer1").get(f"{API}/leave-requests/{made['id']}/pdf").status_code == 403
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{API}/leave-requests/{missing}/pdf").status_code == 404
