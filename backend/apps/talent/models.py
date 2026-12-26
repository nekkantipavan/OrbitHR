"""Hiring, training, appraisal, letter templates and POSH complaints."""

from django.db import models

from apps.org.models import Plant
from apps.people.models import Person
from common.fields import EncryptedCharField
from common.models import TenantModel


class Opening(TenantModel):
    class Status(models.TextChoices):
        OPEN = "open"
        CLOSED = "closed"

    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=120)
    positions = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)


class Candidate(TenantModel):
    class Stage(models.TextChoices):
        APPLIED = "applied"
        SCREENING = "screening"
        INTERVIEW = "interview"
        OFFER = "offer"
        JOINED = "joined"
        REJECTED = "rejected"

    opening = models.ForeignKey(Opening, on_delete=models.PROTECT, related_name="candidates")
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    stage = models.CharField(max_length=10, choices=Stage.choices, default=Stage.APPLIED)
    note = models.CharField(max_length=300, blank=True)


class TrainingSession(TenantModel):
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    title = models.CharField(max_length=150)
    held_on = models.DateField()
    hours = models.DecimalField(max_digits=5, decimal_places=1)
    trainer = models.CharField(max_length=120, blank=True)


class TrainingAttendance(TenantModel):
    session = models.ForeignKey(TrainingSession, on_delete=models.CASCADE, related_name="attendance")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="trainings")
    completed = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "person"], name="one_attendance_per_session")]


class AppraisalCycle(TenantModel):
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()


class AppraisalReview(TenantModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        FINAL = "final"

    cycle = models.ForeignKey(AppraisalCycle, on_delete=models.PROTECT, related_name="reviews")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="reviews")
    rating = models.PositiveSmallIntegerField()
    comments = models.CharField(max_length=2000, blank=True)
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.DRAFT)
    reviewer_id = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cycle", "person"], name="one_review_per_cycle")]


class LetterTemplate(TenantModel):
    name = models.CharField(max_length=80)
    body = models.TextField()


class PoshComplaint(TenantModel):
    """A complaint under the sexual harassment law. Seen only by the committee; the words are stored encrypted."""

    class Status(models.TextChoices):
        RECEIVED = "received"
        INQUIRY = "inquiry"
        CLOSED = "closed"

    received_on = models.DateField()
    complainant = EncryptedCharField(max_length=120)
    respondent = EncryptedCharField(max_length=120)
    details = EncryptedCharField(max_length=4000)
    outcome = EncryptedCharField(max_length=4000, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.RECEIVED)
    closed_on = models.DateField(null=True, blank=True)
