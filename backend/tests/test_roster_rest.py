"""Planned rest: warn when the roster gives someone less rest between two shifts than the policy asks for."""

from datetime import date, time

import pytest

from apps.rostering.models import RosterOverride
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_user
from .test_attendance_api import API, MON, plant_world  # noqa: F401

pytestmark = pytest.mark.django_db


def plan(acme, person, day, shift):
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=person, date=day, shift=shift)


def test_a_night_shift_followed_by_an_early_shift_is_flagged(acme, plant_world):  # noqa: F811
    e1, e2 = plant_world["people"]
    with tenant_context(acme.id):
        night = Shift.objects.create(code="NS", name="Night", start_time=time(22), end_time=time(6))
        early = Shift.objects.create(code="ES", name="Early", start_time=time(6), end_time=time(14))
    tue = date(2025, 1, 7)
    plan(acme, e1, MON, night)
    plan(acme, e1, tue, early)  # leaves at 06:00, back at 06:00: no rest
    plan(acme, e2, MON, early)
    plan(acme, e2, tue, early)  # 16 hours between: fine
    plant = str(plant_world["plant"].id)
    body = logged_in_client(acme).get(f"{API}/attendance/roster-rest", {"plant": plant, "week": "2025-01-06"}).json()
    assert [(w["person"]["employee_code"], w["date"], w["rest_hours"], w["required"]) for w in body["warnings"]] == [
        ("E1", "2025-01-07", 0.0, 8)
    ]


def test_the_check_looks_across_the_week_boundary_and_skips_days_off(acme, plant_world):  # noqa: F811
    e1, _ = plant_world["people"]
    with tenant_context(acme.id):
        night = Shift.objects.create(code="NS", name="Night", start_time=time(22), end_time=time(6))
        early = Shift.objects.create(code="ES", name="Early", start_time=time(6), end_time=time(14))
    sunday, next_monday, tuesday = date(2025, 1, 5), date(2025, 1, 6), date(2025, 1, 7)
    plan(acme, e1, sunday, night)
    plan(acme, e1, next_monday, early)  # Sunday night into Monday early: flagged on Monday
    plan(acme, e1, tuesday, None)  # a day off is never a clash
    plant = str(plant_world["plant"].id)
    body = logged_in_client(acme).get(f"{API}/attendance/roster-rest", {"plant": plant, "week": "2025-01-06"}).json()
    assert [w["date"] for w in body["warnings"]] == ["2025-01-06"]


def test_roster_rest_needs_permission_and_a_plant(acme, globex, plant_world):  # noqa: F811
    plant = str(plant_world["plant"].id)
    assert logged_in_client(acme).get(f"{API}/attendance/roster-rest", {"week": "2025-01-06"}).status_code == 400
    make_user(acme, "nobody", roles=())
    assert (
        logged_in_client(acme, "nobody")
        .get(f"{API}/attendance/roster-rest", {"plant": plant, "week": "2025-01-06"})
        .status_code
        == 403
    )
