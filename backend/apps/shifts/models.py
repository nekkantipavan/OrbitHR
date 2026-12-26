from django.db import models

from common.models import TenantModel


class Shift(TenantModel):
    """A shift a company runs. Companies define their own: nothing here is hardcoded.

    Times may be empty until the company enters them. A shift whose end is not after its start
    runs past midnight."""

    code = models.CharField(max_length=6)
    name = models.CharField(max_length=60)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    colour = models.CharField(max_length=7, default="#5b6b78")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_shift_code_per_tenant")]
        ordering = ["code"]

    @property
    def ends_next_day(self) -> bool:
        return bool(self.start_time and self.end_time and self.end_time <= self.start_time)

    def __str__(self):
        return self.code


class RotationPattern(TenantModel):
    """A repeating weekly sequence, one shift per week: [SS, MS] means SS one week, MS the next, then again."""

    name = models.CharField(max_length=80)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_rotation_name_per_tenant")]
        ordering = ["name"]


class RotationStep(TenantModel):
    pattern = models.ForeignKey(RotationPattern, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveSmallIntegerField(help_text="0 is the first week of the cycle.")
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pattern", "position"], name="uniq_step_position")]
        ordering = ["position"]
