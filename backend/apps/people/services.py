from datetime import date, timedelta

from django.db import transaction

from .models import Employment, Person


class EmploymentError(ValueError):
    pass


@transaction.atomic
def change_employment(person: Person, *, effective_from: date, **fields) -> Employment:
    """Start a new job period on `effective_from`, closing the person's open one.

    `fields` are the Employment columns (designation, plant, org_unit, ...). The previous
    period ends the day the new one starts. Backdating before the open period began is
    refused: it would need to rewrite history, which is a separate, audited operation.
    """
    current = Employment.objects.select_for_update().filter(person=person, valid_to__isnull=True).first()
    if current is not None:
        if effective_from <= current.valid_from:
            raise EmploymentError("The new period must start after the current one began.")
        current.valid_to = effective_from
        current.save(update_fields=["valid_to", "updated_at"])
    return Employment.objects.create(person=person, valid_from=effective_from, **fields)


@transaction.atomic
def end_employment(person: Person, *, last_working_day: date, today: date) -> Person:
    """Close the open job the day after the last working day. Until that day has passed the person is on notice."""
    if person.status == Person.Status.EXITED:
        raise EmploymentError("This person has already left.")
    current = Employment.objects.select_for_update().filter(person=person, valid_to__isnull=True).first()
    if current is None:
        # someone on notice: the job already has an end, which may be moved
        current = Employment.objects.select_for_update().filter(person=person).order_by("-valid_from").first()
    if current is None:
        raise EmploymentError("This person has no job to end.")
    if last_working_day < current.valid_from:
        raise EmploymentError("The last working day is before the current job began.")
    current.valid_to = last_working_day + timedelta(days=1)
    current.save(update_fields=["valid_to", "updated_at"])
    person.exited_on = last_working_day
    person.status = Person.Status.EXITED if last_working_day <= today else Person.Status.NOTICE
    person.save(update_fields=["exited_on", "status", "updated_at"])
    return person
