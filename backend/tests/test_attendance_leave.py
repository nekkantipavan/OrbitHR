from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.attendance import services as attendance
from apps.attendance.models import AttendanceDay, Badge
from apps.leave import services as leave
from apps.leave.models import Holiday, LeaveType
from apps.org.models import Plant
from apps.people.models import Employment, Person
from apps.rostering.models import RosterOverride
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db

IST = ZoneInfo("Asia/Kolkata")
MON, TUE, WED = date(2025, 1, 6), date(2025, 1, 7), date(2025, 1, 8)
MAKER, BOSS = uuid4(), uuid4()


@pytest.fixture
def world(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        person = Person.objects.create(employee_code="E1", first_name="Asha")
        Employment.objects.create(
            person=person, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=gs
        )
        Badge.objects.create(person=person, badge_id="B-E1")
        casual = LeaveType.objects.create(code="CL", name="Casual", annual_days=Decimal("12"))
    return {"plant": plant, "person": person, "casual": casual}


def day(acme, person, d):
    with tenant_context(acme.id):
        return AttendanceDay.objects.filter(person=person, date=d).first()


def take_leave(w, start, end):
    req = leave.request_leave(
        person=w["person"], leave_type=w["casual"], start=start, end=end, half_day=False, reason="", requested_by=MAKER
    )
    return leave.decide(req, decided_by=BOSS, approve=True, note="")


def test_approved_leave_with_no_punches_shows_as_leave(acme, world):
    with tenant_context(acme.id):
        take_leave(world, MON, TUE)
        attendance.compute_day(world["person"], MON)
    assert day(acme, world["person"], MON).status == "leave"


def test_a_holiday_with_no_punches_shows_as_holiday_but_only_for_that_plant(acme, world):
    with tenant_context(acme.id):
        other = Plant.objects.create(legal_entity=world["plant"].legal_entity, code="P2", name="Second", state="TG")
        Holiday.objects.create(date=MON, name="Fest", plant=other)
        Holiday.objects.create(date=TUE, name="Founders day")
        attendance.compute_day(world["person"], MON)
        attendance.compute_day(world["person"], TUE)
    assert day(acme, world["person"], MON).status == "absent"
    assert day(acme, world["person"], TUE).status == "holiday"


def test_a_planned_day_off_stays_off_even_on_a_holiday_or_leave(acme, world):
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=world["person"], date=MON, shift=None)
        Holiday.objects.create(date=MON, name="Fest")
        attendance.compute_day(world["person"], MON)
    assert day(acme, world["person"], MON).status == "off"


def test_someone_who_comes_in_on_leave_or_a_holiday_is_counted_as_working(acme, world):
    with tenant_context(acme.id):
        Holiday.objects.create(date=MON, name="Fest")
        for hh in (9, 17):
            at = datetime.combine(MON, time(hh), tzinfo=IST)
            attendance.record_punch(
                uid=f"u{hh}", device_code="g", badge_id="B-E1", method="rfid", punched_at=at, received_at=at
            )
    assert day(acme, world["person"], MON).status == "present"


def test_leave_today_or_in_the_future_shows_at_once(acme, world):
    today = timezone.now().astimezone(IST).date()
    with tenant_context(acme.id):
        # a day that has not ended is left unmarked, unless leave covers it
        attendance.compute_day(world["person"], today + timedelta(days=30))
        assert not AttendanceDay.objects.filter(person=world["person"]).exists()
        start = today + timedelta(days=30)
        req = leave.request_leave(
            person=world["person"], leave_type=world["casual"], start=start, end=start, half_day=False,
            reason="", requested_by=MAKER,
        )  # fmt: skip
        leave.decide(req, decided_by=BOSS, approve=True, note="")
        status = AttendanceDay.objects.get(person=world["person"], date=start).status
    assert status == "leave"


def test_approving_leave_updates_the_days_it_covers_and_cancelling_puts_them_back(acme, world):
    with tenant_context(acme.id):
        req = leave.request_leave(
            person=world["person"], leave_type=world["casual"], start=MON, end=TUE, half_day=False,
            reason="", requested_by=MAKER,
        )  # fmt: skip
        attendance.process_date(MON)
        attendance.process_date(TUE)
        assert AttendanceDay.objects.get(person=world["person"], date=MON).status == "absent"
        leave.decide(req, decided_by=BOSS, approve=True, note="")
        assert {d.status for d in AttendanceDay.objects.filter(person=world["person"])} == {"leave"}
        leave.cancel(req)
        assert {d.status for d in AttendanceDay.objects.filter(person=world["person"])} == {"absent"}


def test_adding_and_removing_a_holiday_updates_that_day(acme, world):
    with tenant_context(acme.id):
        attendance.process_date(WED)
        assert AttendanceDay.objects.get(person=world["person"], date=WED).status == "absent"
        holiday = Holiday.objects.create(date=WED, name="Fest")
        leave.announce_holiday(None, WED)
        assert AttendanceDay.objects.get(person=world["person"], date=WED).status == "holiday"
        holiday.delete()
        leave.announce_holiday(None, WED)
        assert AttendanceDay.objects.get(person=world["person"], date=WED).status == "absent"


def test_a_person_with_no_schedule_shows_leave_and_holiday_but_is_otherwise_off(acme, world):
    with tenant_context(acme.id):
        Employment.objects.filter(person=world["person"]).update(shift=None)
        Holiday.objects.create(date=TUE, name="Fest")
        take_leave(world, WED, WED)
        for d in (MON, TUE, WED):
            attendance.compute_day(world["person"], d)
        got = {d.date: d.status for d in AttendanceDay.objects.filter(person=world["person"])}
    assert got == {MON: "off", TUE: "holiday", WED: "leave"}
