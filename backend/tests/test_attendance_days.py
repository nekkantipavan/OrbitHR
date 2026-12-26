from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.attendance import services
from apps.attendance.models import AttendanceDay, AttendancePolicy, Badge, Punch, Regularisation
from apps.people.models import Employment, Person
from apps.rostering.models import RosterOverride
from apps.shifts.models import Shift
from common.tenancy import tenant_context

from .conftest import make_org

pytestmark = pytest.mark.django_db

IST = ZoneInfo("Asia/Kolkata")
MON = date(2025, 1, 6)
TUE = date(2025, 1, 7)


def at(day, hh, mm=0):
    return datetime.combine(day, time(hh, mm), tzinfo=IST)


@pytest.fixture
def world(acme):
    plant, dept, designation = make_org(acme)
    with tenant_context(acme.id):
        gs = Shift.objects.create(code="GS", name="General", start_time=time(9), end_time=time(17))
        ms = Shift.objects.create(code="MS", name="Moon", start_time=time(22), end_time=time(6))
        bare = Shift.objects.create(code="XX", name="No times")
        out = {"plant": plant, "gs": gs, "ms": ms, "bare": bare, "designation": designation}

        def person(code, shift=None):
            p = Person.objects.create(employee_code=code, first_name=code)
            Employment.objects.create(
                person=p, designation=designation, plant=plant, org_unit=dept, valid_from=date(2024, 1, 1), shift=shift
            )
            Badge.objects.create(person=p, badge_id=f"B-{code}")
            return p

        out["day"] = person("DAY", gs)
        out["night"] = person("NIGHT", ms)
        out["noshift"] = person("FREE")
        out["bare_p"] = person("BARE", bare)
        out["person"] = person
    return out


def punch(tenant, person, when, uid=None):
    with tenant_context(tenant.id):
        return services.record_punch(
            uid=uid or f"{person.employee_code}-{when.isoformat()}",
            device_code="gate-1",
            badge_id=f"B-{person.employee_code}",
            method="rfid",
            punched_at=when,
            received_at=when,
        )


def day_of(tenant, person, day):
    with tenant_context(tenant.id):
        return AttendanceDay.objects.get(person=person, date=day)


def test_a_normal_day_is_present_with_no_lateness_or_overtime(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 8, 55))
    punch(acme, p, at(MON, 17, 5))
    d = day_of(acme, p, MON)
    assert (d.status, d.worked_minutes, d.late_minutes, d.early_out_minutes, d.overtime_minutes) == (
        "present",
        490,
        0,
        0,
        0,
    )
    assert d.shift_id == world["gs"].id and d.punch_count == 2 and not d.regularised


@pytest.mark.parametrize("first_in,late", [((9, 8), 0), ((9, 10), 0), ((9, 11), 11), ((9, 25), 25)])
def test_lateness_is_counted_only_beyond_the_grace_period(acme, world, first_in, late):
    p = world["day"]
    punch(acme, p, at(MON, *first_in))
    punch(acme, p, at(MON, 18, 0))
    assert day_of(acme, p, MON).late_minutes == late


def test_leaving_early_is_counted_and_a_short_day_is_a_half_day(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    punch(acme, p, at(MON, 14, 0))
    d = day_of(acme, p, MON)
    assert (d.early_out_minutes, d.worked_minutes, d.status) == (180, 300, "half_day")


def test_a_very_short_day_counts_as_absent(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    punch(acme, p, at(MON, 11, 0))
    assert day_of(acme, p, MON).status == "absent"


@pytest.mark.parametrize("leaves,overtime", [((17, 20), 0), ((17, 30), 30), ((18, 0), 60)])
def test_overtime_counts_once_it_reaches_the_threshold_and_then_in_full(acme, world, leaves, overtime):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    punch(acme, p, at(MON, *leaves))
    assert day_of(acme, p, MON).overtime_minutes == overtime


def test_one_punch_is_a_missing_punch_not_a_full_day(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    d = day_of(acme, p, MON)
    assert (d.status, d.worked_minutes, d.punch_count) == ("missing_punch", 0, 1) and d.last_out is None


def test_no_punches_is_absent_on_a_scheduled_day_and_off_on_an_unscheduled_one(acme, world):
    with tenant_context(acme.id):
        services.process_date(MON)
    assert day_of(acme, world["day"], MON).status == "absent"
    assert day_of(acme, world["noshift"], MON).status == "off"


def test_work_on_a_day_off_is_all_overtime(acme, world):
    p = world["noshift"]
    punch(acme, p, at(MON, 10, 0))
    punch(acme, p, at(MON, 15, 0))
    d = day_of(acme, p, MON)
    assert (d.status, d.worked_minutes, d.overtime_minutes) == ("half_day", 300, 300)


def test_a_day_off_override_turns_a_scheduled_day_into_one(acme, world):
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=world["day"], date=MON, shift=None)
        services.process_date(MON)
    assert day_of(acme, world["day"], MON).status == "off"


def test_a_shift_without_times_is_measured_against_the_full_day_rule(acme, world):
    p = world["bare_p"]
    punch(acme, p, at(MON, 7, 0))
    punch(acme, p, at(MON, 16, 0))  # 9 hours; full day is 8
    d = day_of(acme, p, MON)
    assert (d.status, d.late_minutes, d.early_out_minutes, d.overtime_minutes) == ("present", 0, 0, 60)


def test_a_night_shift_belongs_to_the_day_it_started(acme, world):
    p = world["night"]
    punch(acme, p, at(MON, 21, 50))
    punch(acme, p, at(TUE, 6, 10))
    mon, tue = day_of(acme, p, MON), day_of(acme, p, TUE)
    assert (mon.status, mon.worked_minutes, mon.punch_count) == ("present", 500, 2)
    assert tue.punch_count == 0 and tue.status == "absent"  # Tuesday's own shift has not started


def test_a_night_workers_morning_punch_does_not_make_the_next_day_a_working_day_off(acme, world):
    p = world["night"]
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=p, date=TUE, shift=None)
    punch(acme, p, at(MON, 21, 55))
    punch(acme, p, at(TUE, 6, 5))
    assert day_of(acme, p, MON).status == "present"
    assert day_of(acme, p, TUE).status == "off" and day_of(acme, p, TUE).punch_count == 0


def test_punches_between_two_shifts_go_to_the_nearer_day(acme, world):
    """Night shift ends 06:00 Tuesday; the same person has a day shift from 09:00 Tuesday. The cut is 07:30."""
    p = world["night"]
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=p, date=TUE, shift=world["gs"])
    punch(acme, p, at(MON, 22, 0))
    punch(acme, p, at(TUE, 7, 0))  # before the cut: the night shift's out punch
    punch(acme, p, at(TUE, 8, 0))  # after the cut: the day shift's in punch
    punch(acme, p, at(TUE, 17, 0))
    mon, tue = day_of(acme, p, MON), day_of(acme, p, TUE)
    assert (mon.punch_count, mon.last_out) == (2, at(TUE, 7, 0))
    assert (tue.punch_count, tue.first_in) == (2, at(TUE, 8, 0))


def test_the_same_punch_delivered_twice_counts_once(acme, world):
    p = world["day"]
    _, first = punch(acme, p, at(MON, 9, 0), uid="same")
    _, second = punch(acme, p, at(MON, 9, 0), uid="same")
    assert (first, second) == (True, False)
    with tenant_context(acme.id):
        assert Punch.objects.count() == 1


def test_a_punch_from_an_unknown_badge_is_kept_and_attached_once_the_badge_is_assigned(acme, world):
    with tenant_context(acme.id):
        newcomer = world["person"]("NEW", world["gs"])
        Badge.objects.filter(person=newcomer).delete()
        services.record_punch(
            uid="u1",
            device_code="gate-1",
            badge_id="B-9999",
            method="rfid",
            punched_at=at(MON, 9, 0),
            received_at=at(MON, 9, 0),
        )
        services.record_punch(
            uid="u2",
            device_code="gate-1",
            badge_id="B-9999",
            method="rfid",
            punched_at=at(MON, 17, 0),
            received_at=at(MON, 17, 0),
        )
        assert Punch.objects.filter(person__isnull=True).count() == 2
        badge = Badge.objects.create(person=newcomer, badge_id="B-9999")
        assert services.link_badge_punches(badge) == 2
        assert Punch.objects.filter(person__isnull=True).count() == 0
    assert day_of(acme, newcomer, MON).status == "present"


def test_an_approved_correction_replaces_the_punches_and_a_pending_one_does_not(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))  # forgot to punch out
    with tenant_context(acme.id):
        reg = Regularisation.objects.create(
            person=p,
            date=MON,
            requested_in=at(MON, 9, 0),
            requested_out=at(MON, 17, 0),
            reason="Forgot",
            requested_by_id="00000000-0000-0000-0000-000000000001",
        )
        services.compute_day(p, MON)
    assert day_of(acme, p, MON).status == "missing_punch"
    with tenant_context(acme.id):
        reg.status = "approved"
        reg.save()
        services.compute_day(p, MON)
    d = day_of(acme, p, MON)
    assert (d.status, d.worked_minutes, d.regularised) == ("present", 480, True)


def test_people_without_a_job_that_day_get_no_row_and_leavers_are_skipped(acme, world):
    with tenant_context(acme.id):
        Person.objects.filter(pk=world["night"].pk).update(status="exited")
        count = services.process_date(date(2023, 1, 2))  # before anyone joined
        assert count == 0 and AttendanceDay.objects.count() == 0
        assert services.process_date(MON) == 3
        assert not AttendanceDay.objects.filter(person=world["night"]).exists()


def test_the_policy_defaults_exist_once_and_changes_apply(acme, world):
    p = world["day"]
    with tenant_context(acme.id):
        assert services.get_policy().grace_minutes == 10
        assert AttendancePolicy.objects.count() == 1
        AttendancePolicy.objects.update(grace_minutes=0)
    punch(acme, p, at(MON, 9, 5))
    punch(acme, p, at(MON, 17, 0))
    assert day_of(acme, p, MON).late_minutes == 5
    with tenant_context(acme.id):
        assert AttendancePolicy.objects.count() == 1


def test_recomputing_a_day_is_repeatable(acme, world):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    punch(acme, p, at(MON, 17, 0))
    with tenant_context(acme.id):
        services.compute_day(p, MON)
        services.compute_day(p, MON)
        assert AttendanceDay.objects.filter(person=p, date=MON).count() == 1
        assert services.local_date(at(MON, 23, 0)) == MON and timedelta(0) == timedelta(0)


def test_a_punch_today_does_not_create_an_absent_row_for_tomorrow(acme, world, settings):
    from django.utils import timezone

    p = world["day"]
    now = at(timezone.now().astimezone(IST).date(), 12)  # noon, so the result does not depend on the clock
    with tenant_context(acme.id):
        services.record_punch(
            uid="live", device_code="gate-1", badge_id="B-DAY", method="rfid", punched_at=now, received_at=now
        )
        dates = set(AttendanceDay.objects.filter(person=p).values_list("date", flat=True))
    assert now.date() in dates
    assert now.date() + timedelta(days=1) not in dates


def test_a_day_that_has_not_ended_without_punches_is_not_marked_absent(acme, world):
    from django.utils import timezone

    today = timezone.now().astimezone(IST).date()
    with tenant_context(acme.id):
        services.compute_day(world["day"], today)
        assert not AttendanceDay.objects.filter(person=world["day"], date=today).exists()
        services.compute_day(world["day"], today - timedelta(days=1))
        assert AttendanceDay.objects.get(person=world["day"], date=today - timedelta(days=1)).status in (
            "absent",
            "off",
        )


@pytest.mark.parametrize("out", [(23, 0), (23, 40), (0, 30)])
def test_a_very_late_way_out_still_belongs_to_its_day(acme, world, out):
    p = world["day"]
    punch(acme, p, at(MON, 9, 0))
    punch(acme, p, at(MON if out[0] > 12 else TUE, *out))
    d = day_of(acme, p, MON)
    assert d.punch_count == 2 and d.status == "present"
    assert d.overtime_minutes == d.worked_minutes - 480


@pytest.mark.parametrize("who", ["day", "night", "noshift", "bare_p"])
def test_neighbouring_days_leave_no_gap_and_no_overlap(acme, world, who):
    from apps.rostering import services as roster

    p = world[who]
    with tenant_context(acme.id):
        _, mon = roster.plan_on(p, MON)
        _, tue = roster.plan_on(p, TUE)
        assert services.window(p, MON, mon)[1] == services.window(p, TUE, tue)[0]


@pytest.mark.parametrize("off_day", [MON, TUE])
def test_no_gap_next_to_a_day_off(acme, world, off_day):
    from apps.rostering import services as roster

    p = world["day"]
    with tenant_context(acme.id):
        RosterOverride.objects.create(person=p, date=off_day, shift=None)
        _, mon = roster.plan_on(p, MON)
        _, tue = roster.plan_on(p, TUE)
        assert services.window(p, MON, mon)[1] == services.window(p, TUE, tue)[0]
