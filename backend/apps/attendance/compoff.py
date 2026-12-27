"""Who worked on a day off or a holiday, and giving them comp-off for it."""

from datetime import date
from decimal import Decimal

from django.db import transaction

from apps.leave import services as leave_services
from apps.leave.models import CompOff
from apps.rostering import services as roster

from .models import AttendanceDay

DAYS = {"present": Decimal("1.0"), "half_day": Decimal("0.5")}


class CompOffError(ValueError):
    """The message is written for the person using the app."""


def _earns(row: AttendanceDay, plant_id) -> bool:
    return row.status in DAYS and (row.shift_id is None or leave_services.holiday_on(plant_id, row.date) is not None)


def candidates(plant, start: date, end: date) -> list[dict]:
    jobs = list(roster.jobs_between(start, end, plant_id=plant.id).select_related("person"))
    people = {j.person_id: j.person for j in jobs}
    days = AttendanceDay.objects.filter(person__in=people, date__range=(start, end), status__in=DAYS)
    given = set(
        CompOff.objects.filter(person__in=people, worked_on__range=(start, end)).values_list("person_id", "worked_on")
    )
    rows = [
        {
            "person": people[r.person_id],
            "date": r.date,
            "days": DAYS[r.status],
            "granted": (r.person_id, r.date) in given,
        }
        for r in days
        if _earns(r, plant.id)
    ]
    return sorted(rows, key=lambda r: (r["date"], r["person"].employee_code))


@transaction.atomic
def grant(person, day: date, leave_type, granted_by) -> CompOff:
    row = AttendanceDay.objects.filter(person=person, date=day).first()
    job = roster.job_on(list(roster.jobs_between(day, day, person=person)), day)
    if row is None or job is None or not _earns(row, job.plant_id):
        raise CompOffError("This person did not work a day off or a holiday on that date.")
    if leave_type.annual_days is None:
        raise CompOffError("Choose a leave type that has a yearly limit, such as a comp-off type with 0 days.")
    if CompOff.objects.filter(person=person, worked_on=day).exists():
        raise CompOffError("Comp-off has already been given for that day.")
    return CompOff.objects.create(
        person=person, leave_type=leave_type, worked_on=day, days=DAYS[row.status], granted_by_id=granted_by
    )
