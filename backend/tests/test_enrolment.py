"""The enrolment list: who at a plant has a card, fingerprint or QR id on file, and who has none."""

import pytest

from apps.attendance.models import Badge
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_attendance_api import API, plant_world  # noqa: F401

pytestmark = pytest.mark.django_db


def test_the_list_shows_who_is_enrolled_and_who_is_not(acme, plant_world):  # noqa: F811
    e1, e2 = plant_world["people"]
    with tenant_context(acme.id):  # the world gives each person one card, B-E1 and B-E2
        Badge.objects.filter(person=e2).update(is_active=False)
        Badge.objects.create(person=e1, badge_id="CARD-1")
    plant = str(plant_world["plant"].id)
    body = logged_in_client(acme).get(f"{API}/attendance/enrolment", {"plant": plant}).json()
    rows = {r["person"]["employee_code"]: r for r in body["rows"]}
    assert rows["E1"]["badge_ids"] == ["B-E1", "CARD-1"] and rows["E2"]["badge_ids"] == []
    assert body["totals"] == {"staff": 2, "enrolled": 1, "not_enrolled": 1}


def test_the_list_needs_a_plant_permission_and_stays_inside_the_company(acme, globex, plant_world):  # noqa: F811
    plant = str(plant_world["plant"].id)
    assert logged_in_client(acme).get(f"{API}/attendance/enrolment").status_code == 400
    make_user(acme, "nobody", roles=())
    assert logged_in_client(acme, "nobody").get(f"{API}/attendance/enrolment", {"plant": plant}).status_code == 403
    make_user(globex)
    assert logged_in_client(globex).get(f"{API}/attendance/enrolment", {"plant": plant}).status_code == 404
