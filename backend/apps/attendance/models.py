from django.db import models

from apps.org.models import Plant
from apps.people.models import Person
from apps.shifts.models import Shift
from common.models import TenantModel


class AttendancePolicy(TenantModel):
    """Company-wide attendance rules. One row per company, created with defaults on first use."""

    allow_biometric = models.BooleanField(default=True, help_text="Fingerprint or face machine punches count.")
    allow_rfid = models.BooleanField(default=True, help_text="RFID or NFC card punches count.")
    allow_qr = models.BooleanField(default=True, help_text="Staff badge QR punches count.")

    grace_minutes = models.PositiveSmallIntegerField(
        default=10, help_text="Lateness or early leaving within this is ignored."
    )
    half_day_minutes = models.PositiveSmallIntegerField(
        default=240, help_text="Worked time below this counts as absent."
    )
    full_day_minutes = models.PositiveSmallIntegerField(
        default=480, help_text="Worked time from this counts as a full day."
    )
    overtime_after_minutes = models.PositiveSmallIntegerField(
        default=30, help_text="Time beyond the shift only counts as overtime once it reaches this."
    )
    # Working-time limits, checked on the compliance report. Defaults follow the Factories Act; states differ.
    weekly_hours = models.PositiveSmallIntegerField(default=48, help_text="Most hours worked in a week.")
    daily_hours = models.DecimalField(
        max_digits=4, decimal_places=1, default=10.5, help_text="Most hours in one day, overtime included."
    )
    days_in_row = models.PositiveSmallIntegerField(default=10, help_text="Most days in a row without a day off.")
    rest_hours = models.PositiveSmallIntegerField(default=8, help_text="Least rest between two days' work.")
    quarter_overtime_hours = models.PositiveSmallIntegerField(default=75, help_text="Most overtime in a quarter.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant"], name="one_policy_per_tenant")]


class Device(TenantModel):
    """A punch device. `code` is the id the gateway stamps on its punches (the part after the company in its token)."""

    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="+")
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    kind = models.CharField(
        max_length=12,
        default="biometric",
        choices=[("biometric", "Biometric"), ("rfid", "RFID card"), ("qr", "QR scanner")],
    )
    location = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_device_code_per_tenant")]


class Badge(TenantModel):
    """The card, fingerprint or QR id that a device reports for a person. An id can belong to one active person."""

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="badges")
    badge_id = models.CharField(max_length=40)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "badge_id"], condition=models.Q(is_active=True), name="one_active_owner_per_badge"
            )
        ]


class Punch(TenantModel):
    """One raw event from a device. Kept as received; attendance is worked out from these."""

    punch_uid = models.CharField(
        max_length=64, help_text="Set by the gateway; the same punch sent twice has the same id."
    )
    device_code = models.CharField(max_length=40)
    badge_id = models.CharField(max_length=40)
    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True, blank=True, related_name="punches")
    punched_at = models.DateTimeField()
    method = models.CharField(max_length=12)
    received_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "punch_uid"], name="uniq_punch_per_tenant")]
        indexes = [models.Index(fields=["person", "punched_at"], name="punch_person_time")]


class AttendanceDay(TenantModel):
    """What a person did on one day, worked out from punches (or an approved correction) and the roster."""

    class Status(models.TextChoices):
        PRESENT = "present"
        HALF_DAY = "half_day"
        ABSENT = "absent"
        OFF = "off"
        MISSING_PUNCH = "missing_punch"
        LEAVE = "leave"
        HOLIDAY = "holiday"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="attendance_days")
    date = models.DateField()
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    status = models.CharField(max_length=14, choices=Status.choices)
    first_in = models.DateTimeField(null=True, blank=True)
    last_out = models.DateTimeField(null=True, blank=True)
    punch_count = models.PositiveSmallIntegerField(default=0)
    worked_minutes = models.PositiveIntegerField(default=0)
    late_minutes = models.PositiveIntegerField(default=0)
    early_out_minutes = models.PositiveIntegerField(default=0)
    overtime_minutes = models.PositiveIntegerField(default=0)
    regularised = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "date"], name="one_attendance_row_per_person_day")]


class Regularisation(TenantModel):
    """A request to correct a day (a forgotten punch, a device fault). Once approved it replaces the punches."""

    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="regularisations")
    date = models.DateField()
    requested_in = models.DateTimeField()
    requested_out = models.DateTimeField()
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by_id = models.UUIDField()
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(requested_out__gt=models.F("requested_in")), name="regularisation_out_after_in"
            ),
            models.UniqueConstraint(
                fields=["person", "date"],
                condition=models.Q(status="pending"),
                name="one_pending_regularisation_per_day",
            ),
        ]
