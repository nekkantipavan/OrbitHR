"""Turning raw punches into a daily attendance record.

Which punches belong to a day: two timed shifts in a row split the time between them halfway. Next to a day
without shift times, a timed shift reaches 4 hours before its start or 6 hours after its end. Two days without
times split at midnight. So every punch belongs to exactly one day (a night shift's morning punch goes to the
day the shift started). Times are read in the company time zone (settings.TIME_ZONE, Asia/Kolkata).
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.leave import services as leave_services
from apps.rostering import services as roster

from .models import AttendanceDay, AttendancePolicy, Badge, Device, Punch, Regularisation

BEFORE = timedelta(hours=4)
AFTER = timedelta(hours=6)
Status = AttendanceDay.Status


def tz() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def local_date(moment: datetime) -> date:
    return moment.astimezone(tz()).date()


def get_policy() -> AttendancePolicy:
    policy = AttendancePolicy.objects.first()
    return policy if policy is not None else AttendancePolicy.objects.create()


def _at(day: date, clock) -> datetime:
    return datetime.combine(day, clock, tzinfo=tz())


def _anchor(day: date, slot) -> tuple[datetime, datetime, bool]:
    """The span a day is 'about', and whether it is a timed shift. A day without shift times is its calendar day."""
    shift = slot.shift
    if shift is not None and shift.start_time is not None and shift.end_time is not None:
        end_day = day + timedelta(days=1) if shift.ends_next_day else day
        return _at(day, shift.start_time), _at(end_day, shift.end_time), True
    return _at(day, datetime.min.time()), _at(day + timedelta(days=1), datetime.min.time()), False


def _cut(earlier_end: datetime, later_start: datetime) -> datetime:
    """Where one timed shift's punches stop and the next one's start."""
    if earlier_end >= later_start:
        return earlier_end
    return earlier_end + (later_start - earlier_end) / 2


def _boundary(day: date, slot, next_slot) -> datetime:
    """The moment punches stop belonging to `day` and start belonging to the day after. Both days use this one
    answer, so no punch can fall between them or count twice."""
    _start, end, timed = _anchor(day, slot)
    next_start, _next_end, next_timed = _anchor(day + timedelta(days=1), next_slot)
    if timed and next_timed:
        return _cut(end, next_start)
    if timed:
        return end + AFTER
    if next_timed:
        return next_start - BEFORE
    return next_start


def window(person, day: date, slot) -> tuple[datetime, datetime]:
    """The span of time whose punches belong to `day`. With no job the day before or after, a timed shift gets
    some room either side and a day without times gets its calendar day."""
    start, end, timed = _anchor(day, slot)
    lower, upper = (start - BEFORE, end + AFTER) if timed else (start, end)
    has_prev, prev_slot = roster.plan_on(person, day - timedelta(days=1))
    if has_prev:
        lower = _boundary(day - timedelta(days=1), prev_slot, slot)
    has_next, next_slot = roster.plan_on(person, day + timedelta(days=1))
    if has_next:
        upper = _boundary(day, slot, next_slot)
    return lower, upper


def _minutes(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds() // 60))


def counted_methods(policy) -> list:
    """The punch methods this company trusts. Phone punches are governed by each plant's own switch."""
    methods = ["mobile"]
    for name in ("biometric", "rfid", "qr"):
        if getattr(policy, f"allow_{name}"):
            methods.append(name)
    return methods


@transaction.atomic
def compute_day(person, day: date) -> AttendanceDay | None:
    """Works out and stores one person's day. Returns None (and stores nothing) if they had no job that day, or if
    the day is today or later and nothing has been punched yet (approved leave and holidays still show)."""
    has_job, slot = roster.plan_on(person, day)
    if not has_job:
        AttendanceDay.objects.filter(person=person, date=day).delete()
        return None
    policy = get_policy()
    shift = slot.shift
    grace = timedelta(minutes=policy.grace_minutes)

    approved = (
        Regularisation.objects.filter(person=person, date=day, status=Regularisation.Status.APPROVED)
        .order_by("-decided_at")
        .first()
    )
    if approved:
        first_in, last_out, count = approved.requested_in, approved.requested_out, 2
    else:
        lower, upper = window(person, day, slot)
        times = list(
            Punch.objects.filter(
                person=person, punched_at__gte=lower, punched_at__lt=upper, method__in=counted_methods(policy)
            )
            .order_by("punched_at")
            .values_list("punched_at", flat=True)
        )
        count = len(times)
        first_in = times[0] if times else None
        last_out = times[-1] if count >= 2 else None

    idle = None  # why nobody punched: approved leave or a holiday (a planned day off stays Off)
    if count == 0 and approved is None and not (shift is None and slot.source is not None):
        if leave_services.approved_leave_on(person, day):
            idle = Status.LEAVE
        else:
            job = roster.job_on(list(roster.jobs_between(day, day, person=person)), day)
            if leave_services.holiday_on(job.plant_id, day):
                idle = Status.HOLIDAY

    if count == 0 and approved is None and idle is None and day >= local_date(timezone.now()):
        AttendanceDay.objects.filter(person=person, date=day).delete()  # today is not over: nobody is absent yet
        return None

    worked = late = early = overtime = 0
    if count == 0:
        status = idle or (Status.ABSENT if shift is not None else Status.OFF)
    elif count == 1 or last_out is None:
        status = Status.MISSING_PUNCH
    else:
        worked = _minutes(last_out - first_in)
        if worked >= policy.full_day_minutes:
            status = Status.PRESENT
        elif worked >= policy.half_day_minutes:
            status = Status.HALF_DAY
        else:
            status = Status.ABSENT
        if shift is None:
            expected = 0  # working on a day off: all of it is extra
        elif shift.start_time is not None and shift.end_time is not None:
            start, end, _ = _anchor(day, slot)
            expected = _minutes(end - start)
            if first_in > start + grace:
                late = _minutes(first_in - start)
            if last_out < end - grace:
                early = _minutes(end - last_out)
        else:
            expected = policy.full_day_minutes  # a shift without times: measure against the full-day rule
        extra = worked - expected
        if extra >= policy.overtime_after_minutes:
            overtime = extra

    row, _ = AttendanceDay.objects.update_or_create(
        person=person,
        date=day,
        defaults={
            "shift": shift,
            "status": status,
            "first_in": first_in,
            "last_out": last_out if count >= 2 else None,
            "punch_count": count,
            "worked_minutes": worked,
            "late_minutes": late,
            "early_out_minutes": early,
            "overtime_minutes": overtime,
            "regularised": approved is not None,
        },
    )
    return row


def recompute_around(person, moment: datetime) -> None:
    """A punch can belong to the day before, the day of or the day after its calendar date (night shifts)."""
    centre, today = local_date(moment), local_date(timezone.now())
    for offset in (-1, 0, 1):
        day = centre + timedelta(days=offset)
        if day <= today:  # a day that has not happened yet is not "absent"
            compute_day(person, day)


@transaction.atomic
def record_punch(
    *, uid: str, device_code: str, badge_id: str, method: str, punched_at: datetime, received_at: datetime
):
    """Stores one punch from the gateway and refreshes the affected days. Returns (punch, created)."""
    try:
        with transaction.atomic():
            badge = Badge.objects.filter(badge_id=badge_id, is_active=True).select_related("person").first()
            punch = Punch.objects.create(
                punch_uid=uid,
                device_code=device_code,
                badge_id=badge_id,
                method=method,
                punched_at=punched_at,
                received_at=received_at,
                person=badge.person if badge else None,
            )
    except IntegrityError:
        return Punch.objects.get(punch_uid=uid), False  # the gateway or Redis delivered it twice
    Device.objects.filter(code=device_code).update(last_seen_at=timezone.now())
    if punch.person_id:
        recompute_around(punch.person, punched_at)
    return punch, True


def _metres_between(lat1, lng1, lat2, lng2) -> float:
    from math import asin, cos, radians, sin, sqrt

    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6_371_000 * asin(sqrt(a))


def _current_plant(person):
    from apps.people.models import Employment

    today = timezone.localdate()
    job = (
        Employment.objects.filter(person=person, valid_from__lte=today)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today))
        .select_related("plant")
        .first()
    )
    return job.plant if job else None


def mobile_enabled(person) -> bool:
    plant = _current_plant(person)
    return bool(plant and plant.mobile_checkin and plant.geofence_m and plant.latitude is not None)


@transaction.atomic
def mobile_punch(person, latitude: float, longitude: float) -> dict:
    """A phone punch. Returns {"error", "status"} when refused, else {"punch"}."""
    import uuid

    plant = _current_plant(person)
    if not mobile_enabled(person):
        return {"error": "Phone check-in is not switched on for your plant.", "status": 409}
    away = _metres_between(latitude, longitude, float(plant.latitude), float(plant.longitude))
    if away > plant.geofence_m:
        return {
            "error": (
                f"You are about {round(away)} metres from {plant.name}; "
                f"check-in works within {plant.geofence_m} metres."
            ),
            "status": 403,
        }
    now = timezone.now()
    if Punch.objects.filter(person=person, method="mobile", punched_at__gt=now - timedelta(seconds=60)).exists():
        return {"error": "You just checked in. Wait a minute before punching again.", "status": 429}
    punch = Punch.objects.create(
        punch_uid=uuid.uuid4().hex,
        device_code="mobile",
        badge_id="mobile",
        method="mobile",
        punched_at=now,
        received_at=now,
        person=person,
    )
    recompute_around(person, now)
    return {"punch": punch, "error": None}


@transaction.atomic
def link_badge_punches(badge: Badge) -> int:
    """After a badge is given to a person, attach punches that arrived before anyone owned that badge."""
    loose = Punch.objects.filter(person__isnull=True, badge_id=badge.badge_id)
    moments = list(loose.values_list("punched_at", flat=True))
    loose.update(person=badge.person)
    for day in {local_date(m) + timedelta(days=o) for m in moments for o in (-1, 0, 1)}:
        compute_day(badge.person, day)
    return len(moments)


def process_date(day: date, plant_id=None) -> int:
    """Works out `day` for everyone employed that day (optionally at one plant). Returns how many people."""
    jobs = roster.jobs_between(day, day, **({"plant_id": plant_id} if plant_id else {})).exclude(
        person__status="exited"
    )
    people = {j.person_id: j.person for j in jobs}
    for person in people.values():
        compute_day(person, day)
    return len(people)
