from django.db import models

from apps.people.models import Person
from apps.shifts.models import Shift
from common.models import TenantModel


class RosterOverride(TenantModel):
    """One person on one day working a different shift than their schedule says (a swap, cover, or a day off).
    An empty `shift` means a day off."""

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="roster_overrides")
    date = models.DateField()
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "date"], name="one_override_per_person_per_day")]
