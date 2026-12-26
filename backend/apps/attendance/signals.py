"""Keeps attendance days in step when leave is approved or cancelled and when holidays change."""

from datetime import timedelta

from django.dispatch import receiver

from apps.leave import services as leave
from apps.people.models import Person

from . import services


@receiver(leave.leave_changed)
def leave_changed(sender, person_id, start, end, **kwargs):
    person = Person.objects.filter(pk=person_id).first()
    if person is None:
        return
    for offset in range((end - start).days + 1):
        services.compute_day(person, start + timedelta(days=offset))


@receiver(leave.holidays_changed)
def holidays_changed(sender, plant_id, date, **kwargs):
    services.process_date(date, plant_id)
