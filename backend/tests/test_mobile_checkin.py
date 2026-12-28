"""Punching from a phone: only inside the plant's circle, and only when HR has set one."""

from datetime import date

import pytest

from apps.attendance.models import Punch
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"
GATE = {"latitude": "12.971600", "longitude": "77.594600"}


@pytest.fixture
def world(acme):
    make_user(acme)
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        asha = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(person=asha, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
    hr = logged_in_client(acme)
    user = make_user(acme, "asha", roles=())
    hr.put(f"{API}/people/{asha.id}/login", {"user": str(user.id)}, format="json")
    make_user(acme, "nobody", roles=())
    return {"hr": hr, "plant": plant, "asha": asha, "a": logged_in_client(acme, "asha")}


def set_circle(world, **over):
    body = {**GATE, "enabled": True, "geofence_m": 150, **over}
    return world["hr"].put(f"{API}/plants/{world['plant'].id}/geofence", body, format="json")


def test_hr_sets_and_clears_the_circle(acme, world):
    assert set_circle(world).status_code == 200
    assert set_circle(world, geofence_m=5).status_code == 400  # too small to be reliable
    assert set_circle(world, latitude="95").status_code == 400
    cleared = world["hr"].put(f"{API}/plants/{world['plant'].id}/geofence", {"enabled": False}, format="json")
    assert (
        cleared.status_code == 200 and cleared.json()["mobile_checkin"] is False and cleared.json()["geofence_m"] == 150
    )
    assert world["hr"].put(f"{API}/plants/{world['plant'].id}/geofence", GATE, format="json").status_code == 400
    assert (
        logged_in_client(acme, "nobody")
        .put(f"{API}/plants/{world['plant'].id}/geofence", GATE, format="json")
        .status_code
        == 403
    )


def test_it_is_off_until_hr_switches_it_on_and_the_button_follows(acme, world):
    assert world["a"].get(f"{API}/me/check-in").json() == {"enabled": False}
    set_circle(world)
    assert world["a"].get(f"{API}/me/check-in").json() == {"enabled": True}
    set_circle(world, enabled=False)
    assert world["a"].get(f"{API}/me/check-in").json() == {"enabled": False}
    assert world["a"].post(f"{API}/me/check-in", GATE, format="json").status_code == 409
    assert logged_in_client(acme, "nobody").get(f"{API}/me/check-in").json() == {"enabled": False}


def test_a_check_in_inside_the_circle_becomes_a_punch(acme, world):
    set_circle(world)
    here = {"latitude": "12.971700", "longitude": "77.594700"}  # about 15 m away
    done = world["a"].post(f"{API}/me/check-in", here, format="json")
    assert done.status_code == 201, done.content
    with tenant_context(acme.id):
        punch = Punch.objects.get()
        assert punch.person_id == world["asha"].id and punch.method == "mobile"
    assert world["a"].post(f"{API}/me/check-in", here, format="json").status_code == 429  # pressed twice


def test_outside_the_circle_or_without_one_is_refused(acme, world):
    far = {"latitude": "12.980000", "longitude": "77.594600"}  # about 930 m away
    assert world["a"].post(f"{API}/me/check-in", GATE, format="json").status_code == 409  # not switched on
    set_circle(world)
    refused = world["a"].post(f"{API}/me/check-in", far, format="json")
    assert refused.status_code == 403 and "metres" in refused.json()["detail"]
    assert logged_in_client(acme, "nobody").post(f"{API}/me/check-in", GATE, format="json").status_code == 404
    with tenant_context(acme.id):
        assert Punch.objects.count() == 0
