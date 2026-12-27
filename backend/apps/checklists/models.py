"""Onboarding and offboarding checklists. Templates are company data; starting a checklist copies them to a person."""

from django.db import models

from apps.people.models import Person
from common.models import TenantModel


class Kind(models.TextChoices):
    ONBOARDING = "onboarding"
    OFFBOARDING = "offboarding"


class TemplateTask(TenantModel):
    kind = models.CharField(max_length=12, choices=Kind.choices)
    title = models.CharField(max_length=160)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["kind", "position", "created_at"]


class Task(TenantModel):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="checklist_tasks")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    title = models.CharField(max_length=160)
    position = models.PositiveIntegerField(default=0)
    done_on = models.DateField(null=True, blank=True)
    done_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ["position", "created_at"]
