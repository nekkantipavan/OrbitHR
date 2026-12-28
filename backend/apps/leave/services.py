"""Leave rules. Leave is counted in working days: the days the person was scheduled to work, less holidays.

A day off on the roster is not counted, and neither is a company holiday for the person's plant. A person with
no schedule at all (no shift and no rotation) has every day counted, because nothing says which days are off.
The leave year is the calendar year. A type gives its yearly days at once, or one twelfth a month (accrual) from the
month a person joined. Unused days carry forward as set on the type (see roll_over).
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.dispatch import Signal
from django.utils import timezone

from apps.people.models import Person
from apps.rostering import services as roster
from apps.rostering.models import RosterOverride

from .models import CompOff, Holiday, LeaveCredit, LeaveRequest, LeaveType

MAX_DAYS = 366

# Sent when approved leave starts or stops covering days: person_id, start, end. Attendance listens.
leave_changed = Signal()
# Sent when a holiday is added, changed or removed: plant_id (None means every plant), date.
holidays_changed = Signal()

Status = LeaveRequest.Status


class LeaveRuleError(ValueError):
    """A request or decision breaks a leave rule. The message is written for the person using the app."""


class LeaveForbidden(LeaveRuleError):
    """The person acting is not allowed to take this step on this request (deciding their own request)."""


def holiday_on(plant_id, day: date) -> Holiday | None:
    return Holiday.objects.filter(date=day).filter(Q(plant__isnull=True) | Q(plant_id=plant_id)).first()


def approved_leave_on(person, day: date) -> LeaveRequest | None:
    return (
        LeaveRequest.objects.filter(person=person, status=Status.APPROVED, start_date__lte=day, end_date__gte=day)
        .select_related("leave_type")
        .first()
    )


def _count(person, start: date, end: date) -> tuple[Decimal, bool]:
    """(working days, whether the person had a job on any day of the range)."""
    jobs = list(roster.jobs_between(start, end, person=person))
    overrides = {o.date: o for o in RosterOverride.objects.filter(person=person, date__range=(start, end))}
    holidays = list(Holiday.objects.filter(date__range=(start, end)))
    days, had_job = Decimal("0"), False
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        job = roster.job_on(jobs, day)
        if job is None:
            continue
        had_job = True
        slot = roster.Slot(overrides[day].shift, roster.OVERRIDE) if day in overrides else roster.scheduled(job, day)
        if slot.shift is None and slot.source is not None:
            continue  # a planned day off
        if any(h.date == day and (h.plant_id is None or h.plant_id == job.plant_id) for h in holidays):
            continue
        days += 1
    return days, had_job


def count_days(person, start: date, end: date, half_day: bool) -> Decimal:
    days, _ = _count(person, start, end)
    return Decimal("0.5") if half_day and days else days


def _months_earned(person, year: int, on: date) -> int:
    """Whole months of `year` earned as of `on`, counting the month a person joined and the month of `on`."""
    if on.year < year:
        return 0
    last = 12 if on.year > year else on.month
    first = 1
    if person.joined_on and person.joined_on.year == year:
        first = person.joined_on.month
    elif person.joined_on and person.joined_on.year > year:
        return 0
    return max(0, last - first + 1)


def balance(person, leave_type: LeaveType, year: int, on: date | None = None) -> dict:
    """What a person has, has used and has left for `year`. `on` is the day the balance is read for, which matters
    only for a monthly-accrual type; it defaults to today."""
    on = on or timezone.localdate()

    def total(status):
        return LeaveRequest.objects.filter(
            person=person, leave_type=leave_type, status=status, start_date__year=year
        ).aggregate(t=Sum("days"))["t"] or Decimal("0.0")

    used, pending = total(Status.APPROVED), total(Status.PENDING)
    quota = leave_type.annual_days
    if quota is not None and leave_type.accrual == "monthly":
        quota = (quota * _months_earned(person, year, on) / 12).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if quota is not None:
        carried = LeaveCredit.objects.filter(person=person, leave_type=leave_type, year=year)
        quota += carried.aggregate(t=Sum("days"))["t"] or Decimal("0.0")
        earned = CompOff.objects.filter(person=person, leave_type=leave_type, worked_on__year=year)
        quota += earned.aggregate(t=Sum("days"))["t"] or Decimal("0.0")
    return {
        "quota": quota,
        "used": used,
        "pending": pending,
        "remaining": None if quota is None else quota - used - pending,
    }


@transaction.atomic
def roll_over(year: int) -> int:
    """Move what is left of `year` into the next year for everyone employed on 31 December. Returns the number of
    balances carried."""
    end = date(year, 12, 31)
    jobs = roster.jobs_between(end, end).select_related("person")
    people = {j.person_id: j.person for j in jobs}.values()
    types = LeaveType.objects.filter(is_active=True, annual_days__isnull=False, carry_forward_max__gt=0)
    credited = 0
    for leave_type in types:
        for person in people:
            days = min(
                max(balance(person, leave_type, year, on=end)["remaining"], Decimal("0")), leave_type.carry_forward_max
            )
            if days > 0:
                LeaveCredit.objects.update_or_create(
                    person=person, leave_type=leave_type, year=year + 1, defaults={"days": days}
                )
                credited += 1
            else:
                LeaveCredit.objects.filter(person=person, leave_type=leave_type, year=year + 1).delete()
    return credited


def _check_type_rules(person, leave_type: LeaveType, start: date, days: Decimal, reason: str, own: bool) -> None:
    """The rules a company put on this kind of leave. Notice is only asked of the employee's own requests, so HR
    can still record leave that has already happened."""
    if leave_type.reason_required and not reason.strip():
        raise LeaveRuleError(f"Give a reason for {leave_type.name} leave.")
    longest = leave_type.max_days_per_request
    if longest is not None and days > longest:
        raise LeaveRuleError(f"{leave_type.name} leave can be at most {longest.normalize():f} days at a time.")
    if not leave_type.allowed_in_probation and person.probation_ends and start <= person.probation_ends:
        raise LeaveRuleError(f"{leave_type.name} leave cannot be taken during probation.")
    if own and leave_type.notice_days and (start - timezone.localdate()).days < leave_type.notice_days:
        raise LeaveRuleError(f"Ask for {leave_type.name} leave at least {leave_type.notice_days} days ahead.")


@transaction.atomic
def request_leave(*, person, leave_type, start, end, half_day, reason, requested_by, own: bool = False) -> LeaveRequest:
    if end < start:
        raise LeaveRuleError("The first day must not be after the last day.")
    if (end - start).days >= MAX_DAYS:
        raise LeaveRuleError("A request can cover at most a year.")
    if start.year != end.year:
        raise LeaveRuleError("A request cannot run across two calendar years. Make one request for each year.")
    if half_day and start != end:
        raise LeaveRuleError("A half day must be for one day only.")
    if not leave_type.is_active:
        raise LeaveRuleError("This leave type is not in use.")
    days, had_job = _count(person, start, end)
    if not had_job:
        raise LeaveRuleError("This person has no job on those dates.")
    if days == 0:
        raise LeaveRuleError("Those dates have no working days: they are days off or holidays.")
    if half_day:
        days = Decimal("0.5")
    clash = LeaveRequest.objects.filter(
        person=person, status__in=[Status.PENDING, Status.APPROVED], start_date__lte=end, end_date__gte=start
    )
    if clash.exists():
        raise LeaveRuleError("This person already has leave requested for some of these days.")
    _check_type_rules(person, leave_type, start, days, reason, own)
    left = balance(person, leave_type, start.year, on=start)["remaining"]
    if left is not None and days > left:
        raise LeaveRuleError(f"Not enough leave balance: {left} days left in {start.year}.")
    return LeaveRequest.objects.create(
        person=person,
        leave_type=leave_type,
        start_date=start,
        end_date=end,
        half_day=half_day,
        days=days,
        reason=reason.strip(),
        requested_by_id=requested_by,
    )


def _announce(req: LeaveRequest) -> None:
    leave_changed.send(sender=LeaveRequest, person_id=req.person_id, start=req.start_date, end=req.end_date)


@transaction.atomic
def decide(req: LeaveRequest, *, decided_by, approve: bool, note: str) -> LeaveRequest:
    if req.status != Status.PENDING:
        raise LeaveRuleError("This request has already been decided or cancelled.")
    if req.requested_by_id == decided_by:
        raise LeaveForbidden("A request you raised has to be decided by someone else.")
    req.status = Status.APPROVED if approve else Status.REJECTED
    req.decided_by_id = decided_by
    req.decided_at = timezone.now()
    req.decision_note = note[:300]
    req.save()
    if approve:
        _announce(req)
    return req


@transaction.atomic
def cancel(req: LeaveRequest) -> LeaveRequest:
    if req.status not in (Status.PENDING, Status.APPROVED):
        raise LeaveRuleError(f"This request is {req.status} and cannot be cancelled.")
    was_approved = req.status == Status.APPROVED
    req.status = Status.CANCELLED
    req.save()
    if was_approved:
        _announce(req)
    return req


def announce_holiday(plant_id, day: date) -> None:
    holidays_changed.send(sender=Holiday, plant_id=plant_id, date=day)


def people_for_holiday(plant_id, day: date):
    """People employed that day, at the plant if one is given."""
    filters = {"plant_id": plant_id} if plant_id else {}
    ids = roster.jobs_between(day, day, **filters).values_list("person_id", flat=True)
    return Person.objects.filter(id__in=ids)
