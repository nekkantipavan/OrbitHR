from django.db import models

from apps.org.models import Plant
from apps.people.models import Person
from common.models import TenantModel


class LeaveType(TenantModel):
    """A kind of leave a company gives (casual, sick, earned, unpaid...). Companies define their own."""

    code = models.CharField(max_length=10)
    name = models.CharField(max_length=60)
    is_paid = models.BooleanField(default=True)
    annual_days = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True, help_text="Days per calendar year; empty means no limit."
    )
    is_active = models.BooleanField(default=True)
    accrual = models.CharField(
        max_length=8,
        choices=[("yearly", "All at the start of the year"), ("monthly", "One twelfth each month")],
        default="yearly",
        help_text="Monthly: earned month by month, and from the month a person joined.",
    )
    notice_days = models.PositiveSmallIntegerField(default=0, help_text="Days ahead an employee has to ask.")
    max_days_per_request = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True, help_text="Longest single request; empty means none."
    )
    reason_required = models.BooleanField(default=False)
    allowed_in_probation = models.BooleanField(default=True)
    carry_forward_max = models.DecimalField(
        max_digits=4, decimal_places=1, default=0, help_text="Most unused days moved into the next year."
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_leavetype_code_per_tenant")]
        ordering = ["code"]


class Holiday(TenantModel):
    """A company holiday on one date, for one plant or (plant empty) for every plant."""

    date = models.DateField()
    name = models.CharField(max_length=80)
    plant = models.ForeignKey(Plant, on_delete=models.CASCADE, null=True, blank=True, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "date"], condition=models.Q(plant__isnull=True), name="uniq_holiday_all_plants"
            ),
            models.UniqueConstraint(
                fields=["tenant", "date", "plant"], condition=models.Q(plant__isnull=False), name="uniq_holiday_plant"
            ),
        ]
        ordering = ["date"]


class LeaveRequest(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"
        CANCELLED = "cancelled"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField()
    end_date = models.DateField()
    half_day = models.BooleanField(default=False)
    days = models.DecimalField(max_digits=5, decimal_places=1, help_text="Working days counted when it was requested.")
    reason = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by_id = models.UUIDField()
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")), name="leave_end_not_before_start"
            ),
        ]
        indexes = [models.Index(fields=["person", "start_date"], name="leave_person_start")]


class LeaveCredit(TenantModel):
    """Days carried into `year` from the year before. Written by the year-end run; running it again replaces them."""

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="leave_credits")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.CASCADE, related_name="credits")
    year = models.PositiveSmallIntegerField()
    days = models.DecimalField(max_digits=5, decimal_places=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "person", "leave_type", "year"], name="uniq_leave_credit_per_year"
            )
        ]


class CompOff(TenantModel):
    """Leave earned by working a day off or a holiday. One per person and day worked."""

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="comp_offs")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="comp_offs")
    worked_on = models.DateField()
    days = models.DecimalField(max_digits=3, decimal_places=1)
    granted_by_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "person", "worked_on"], name="uniq_comp_off_per_day")]
