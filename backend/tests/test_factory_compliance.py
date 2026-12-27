"""Working-time limits a factory has to keep, and the muster roll."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.attendance.models import AttendanceDay
from apps.people.models import Employment, Person
from common.tenancy import tenant_context

from .conftest import logged_in_client, make_org, make_user

pytestmark = pytest.mark.django_db

API = "/api/v1"
IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def world(acme):
    make_user(acme)
    plant, _, designation = make_org(acme)
    with tenant_context(acme.id):
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(person=person, designation=designation, plant=plant, valid_from=date(2024, 1, 1))
    return {"plant": plant, "person": person, "hr": logged_in_client(acme)}


def work(person, day, hours, overtime=0, start=9):
    first = datetime(day.year, day.month, day.day, start, tzinfo=IST)
    AttendanceDay.objects.create(
        person=person,
        date=day,
        status="present",
        first_in=first,
        last_out=first + timedelta(hours=hours),
        punch_count=2,
        worked_minutes=int(hours * 60),
        overtime_minutes=int(overtime * 60),
    )


def report(world, start="2025-01-06", end="2025-01-19"):
    return world["hr"].get(f"{API}/attendance/compliance?plant={world['plant'].id}&from={start}&to={end}")


def test_a_normal_week_has_nothing_to_report(acme, world):
    with tenant_context(acme.id):
        for n in range(6):  # Monday to Saturday, 8 hours
            work(world["person"], date(2025, 1, 6) + timedelta(days=n), 8)
    assert report(world).json()["findings"] == []


def test_long_weeks_long_days_no_rest_day_and_short_rest_are_each_found(acme, world):
    person = world["person"]
    with tenant_context(acme.id):
        for n in range(11):  # eleven days in a row from Monday 6 January
            work(person, date(2025, 1, 6) + timedelta(days=n), 8)
        AttendanceDay.objects.filter(person=person, date=date(2025, 1, 7)).update(worked_minutes=11 * 60)
        # leaves late on the 8th and is back early on the 9th
        AttendanceDay.objects.filter(person=person, date=date(2025, 1, 8)).update(
            last_out=datetime(2025, 1, 9, 3, 0, tzinfo=IST)
        )
    found = {(f["rule"], f["date"]) for f in report(world).json()["findings"]}
    assert ("week_hours", "2025-01-06") in found  # 7 x 8 + 3 = 59 hours, over 48
    assert ("day_hours", "2025-01-07") in found
    assert ("rest_between", "2025-01-09") in found  # 6 hours after 03:00
    assert ("no_rest_day", "2025-01-16") in found  # the eleventh day in a row


def test_quarterly_overtime_counts_the_whole_quarter_and_limits_are_settings(acme, world):
    with tenant_context(acme.id):
        for n in range(10):
            work(world["person"], date(2025, 1, 6) + timedelta(days=n * 7), 8, overtime=8)
    ask = report(world, "2025-03-01", "2025-03-31")
    assert [f["rule"] for f in ask.json()["findings"]] == ["quarter_overtime"]  # 80 hours, over 75
    url = f"{API}/attendance/policy"
    assert world["hr"].patch(url, {"quarter_overtime_hours": 100}, format="json").status_code == 200
    assert report(world, "2025-03-01", "2025-03-31").json()["findings"] == []
    assert world["hr"].patch(url, {"weekly_hours": 500}, format="json").status_code == 400


def test_the_muster_roll_has_a_mark_for_every_day_of_the_month(acme, world):
    with tenant_context(acme.id):
        work(world["person"], date(2025, 1, 6), 8)
        AttendanceDay.objects.create(person=world["person"], date=date(2025, 1, 7), status="absent")
    data = world["hr"].get(f"{API}/attendance/muster?plant={world['plant'].id}&month=2025-01").json()
    assert data["days"] == 31
    row = data["rows"][0]
    assert (row["person"]["employee_code"], len(row["marks"])) == ("E1", 31)
    assert row["marks"][5:8] == ["P", "A", ""] and row["present"] == 1 and row["absent"] == 1
    assert world["hr"].get(f"{API}/attendance/muster?plant={world['plant'].id}&month=soon").status_code == 400
