"""Who works which shift on which day.

A person's schedule comes from their job on that day: a fixed shift, or a rotation pattern that moves one
step each week (weeks run Monday to Sunday). A one-day override beats the schedule.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Prefetch, Q

from apps.people.models import Employment
from apps.shifts.models import RotationStep, Shift

from .models import RosterOverride

FIXED, ROTATION, OVERRIDE = "fixed", "rotation", "override"


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class Slot:
    shift: Shift | None
    source: str | None  # fixed, rotation, override, or None when nothing is planned


def scheduled(job: Employment, day: date) -> Slot:
    """The shift a job's own schedule gives on `day`, before any override."""
    pattern = job.rotation_pattern
    if pattern is not None and job.rotation_start is not None:
        steps = list(pattern.steps.all())
        if steps:
            week = (monday(day) - monday(job.rotation_start)).days // 7
            return Slot(steps[week % len(steps)].shift, ROTATION)
    if job.shift_id:
        return Slot(job.shift, FIXED)
    return Slot(None, None)


def jobs_between(start: date, end: date, **filters):
    """Jobs overlapping [start, end], with everything `scheduled` needs already loaded."""
    steps = Prefetch(
        "rotation_pattern__steps", queryset=RotationStep.objects.select_related("shift").order_by("position")
    )
    return (
        Employment.objects.filter(valid_from__lte=end, **filters)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=start))
        .select_related("person", "shift", "rotation_pattern", "designation")
        .prefetch_related(steps)
    )


def job_on(jobs, day: date) -> Employment | None:
    for job in jobs:
        if job.valid_from <= day and (job.valid_to is None or day < job.valid_to):
            return job
    return None


def weekly_roster(plant_id, week_start: date) -> dict:
    week_start = monday(week_start)
    days = [week_start + timedelta(days=i) for i in range(7)]
    jobs = [
        j
        for j in jobs_between(days[0], days[-1], plant_id=plant_id)
        .exclude(person__status="exited")
        .order_by("person__employee_code", "valid_from")
    ]
    by_person: dict = {}
    for job in jobs:
        by_person.setdefault(job.person_id, []).append(job)
    overrides = {
        (o.person_id, o.date): o
        for o in RosterOverride.objects.filter(
            person_id__in=list(by_person), date__range=(days[0], days[-1])
        ).select_related("shift")
    }
    rows = []
    for person_id, person_jobs in by_person.items():
        person = person_jobs[0].person
        cells = []
        for day in days:
            job = job_on(person_jobs, day)
            if job is None:
                cells.append({"date": day, "shift": None, "source": None, "in_plant": False})
                continue
            override = overrides.get((person_id, day))
            slot = Slot(override.shift, OVERRIDE) if override else scheduled(job, day)
            cells.append({"date": day, "shift": slot.shift, "source": slot.source, "in_plant": True})
        rows.append({"person": person, "designation": person_jobs[-1].designation.name, "days": cells})
    return {"week_start": week_start, "days": days, "rows": rows}


def plan_on(person, day: date) -> tuple[bool, Slot]:
    """Whether the person has a job on `day`, and the shift expected that day (override first)."""
    job = job_on(list(jobs_between(day, day, person=person)), day)
    if job is None:
        return False, Slot(None, None)
    override = RosterOverride.objects.filter(person=person, date=day).select_related("shift").first()
    return True, (Slot(override.shift, OVERRIDE) if override else scheduled(job, day))


def shift_on(person, day: date) -> Slot:
    """The shift a person is expected to work on `day` (override first), wherever they are posted."""
    jobs = list(jobs_between(day, day, person=person))
    job = job_on(jobs, day)
    if job is None:
        return Slot(None, None)
    override = RosterOverride.objects.filter(person=person, date=day).select_related("shift").first()
    return Slot(override.shift, OVERRIDE) if override else scheduled(job, day)
