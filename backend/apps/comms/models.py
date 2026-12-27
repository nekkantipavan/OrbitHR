"""Helpdesk tickets and announcements: how staff ask HR things and how HR tells staff things."""

from django.db import models

from apps.org.models import Plant
from apps.people.models import Person
from common.models import TenantModel


class Ticket(TenantModel):
    class Status(models.TextChoices):
        OPEN = "open"
        IN_PROGRESS = "in_progress"
        RESOLVED = "resolved"
        CLOSED = "closed"

    class Priority(models.TextChoices):
        LOW = "low"
        NORMAL = "normal"
        HIGH = "high"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="tickets")
    category = models.CharField(max_length=60)
    subject = models.CharField(max_length=160)
    body = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.NORMAL)
    assigned_to_id = models.UUIDField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class TicketNote(TenantModel):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="notes")
    author_id = models.UUIDField()
    author_name = models.CharField(max_length=150)
    body = models.TextField()
    internal = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at"]


class Announcement(TenantModel):
    title = models.CharField(max_length=160)
    body = models.TextField()
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    plant = models.ForeignKey(Plant, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    created_by_id = models.UUIDField()

    class Meta:
        ordering = ["-created_at"]
