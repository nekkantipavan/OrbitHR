"""Which kinds of punch count: a company that only trusts its fingerprint machines can switch the others off."""

import pytest

from apps.attendance import services
from apps.attendance.models import AttendanceDay, Punch
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_attendance_api import API, MON, at, plant_world  # noqa: F401

pytestmark = pytest.mark.django_db


def punch_with(acme, person, when, uid, method):
    with tenant_context(acme.id):
        services.record_punch(
            uid=uid, device_code="gate-1", badge_id=f"B-{person.employee_code}", method=method,
            punched_at=when, received_at=when,
        )  # fmt: skip


def status_of(acme, person):
    with tenant_context(acme.id):
        services.compute_day(person, MON)
        return AttendanceDay.objects.get(person=person, date=MON).status


def test_every_method_counts_until_switched_off(acme, plant_world):  # noqa: F811
    hr = logged_in_client(acme)
    policy = hr.get(f"{API}/attendance/policy").json()
    assert (policy["allow_biometric"], policy["allow_rfid"], policy["allow_qr"]) == (True, True, True)
    e1 = plant_world["people"][0]
    punch_with(acme, e1, at(MON, 9, 0), "a", "qr")
    punch_with(acme, e1, at(MON, 17, 30), "b", "qr")
    assert status_of(acme, e1) == "present"
    assert hr.patch(f"{API}/attendance/policy", {"allow_qr": False}, format="json").status_code == 200
    assert status_of(acme, e1) == "absent"  # the raw punches are kept but no longer count
    with tenant_context(acme.id):
        assert Punch.objects.filter(person=e1).count() == 2
    hr.patch(f"{API}/attendance/policy", {"allow_qr": True}, format="json")
    assert status_of(acme, e1) == "present"


def test_only_those_who_manage_attendance_may_change_them(acme, plant_world):  # noqa: F811
    make_user(acme, "viewer1", roles=("viewer",))
    assert (
        logged_in_client(acme, "viewer1")
        .patch(f"{API}/attendance/policy", {"allow_rfid": False}, format="json")
        .status_code
        == 403
    )
    assert (
        logged_in_client(acme).patch(f"{API}/attendance/policy", {"allow_rfid": "maybe"}, format="json").status_code
        == 400
    )


def test_a_device_records_its_kind_location_and_notes(acme, plant_world):  # noqa: F811
    hr = logged_in_client(acme)
    body = {"code": "gate-9", "name": "Side gate", "plant": str(plant_world["plant"].id)}
    made = hr.post(
        f"{API}/devices",
        {**body, "kind": "rfid", "location": "Gate 2, near the canteen", "notes": "Bought 2025"},
        format="json",
    )
    assert made.status_code == 201, made.content
    assert (made.json()["kind"], made.json()["location"], made.json()["notes"]) == (
        "rfid",
        "Gate 2, near the canteen",
        "Bought 2025",
    )
    plain = hr.post(f"{API}/devices", {**body, "code": "gate-10"}, format="json").json()
    assert (plain["kind"], plain["location"]) == ("biometric", "")
    assert hr.post(f"{API}/devices", {**body, "code": "gate-11", "kind": "toaster"}, format="json").status_code == 400
    assert (
        hr.patch(f"{API}/devices/{made.json()['id']}", {"location": "Main gate"}, format="json").json()["location"]
        == "Main gate"
    )
