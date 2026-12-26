from datetime import date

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
