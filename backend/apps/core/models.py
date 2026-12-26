from django.db import models

from common.models import BaseModel, TenantModel


class Tenant(BaseModel):
    """A customer company. Not row-level secured: login looks it up before a tenant is set."""

    class Status(models.TextChoices):
        ACTIVE = "active"
        SUSPENDED = "suspended"

    code = models.SlugField(max_length=40, unique=True, help_text="Short name typed at login, e.g. acme")
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)

    def __str__(self):
        return self.code


class AuditLog(TenantModel):
    """Who changed what, and when. Append-only: the database refuses UPDATE and DELETE.

    `actor_id` and `object_id` are plain ids (no foreign keys) so an entry survives
    whatever happens to the records it describes, and so `core` depends on no other app.
    """

    actor_id = models.UUIDField(null=True, blank=True, help_text="Empty for system actions.")
    action = models.CharField(max_length=60, help_text="e.g. people.person.create")
    object_type = models.CharField(max_length=60)
    object_id = models.UUIDField(null=True, blank=True)
    changes = models.JSONField(default=dict)

    class Meta:
        indexes = [
            models.Index(fields=["tenant", "object_id"], name="audit_object_idx"),
            models.Index(fields=["tenant", "-created_at"], name="audit_recent_idx"),
        ]

    def __str__(self):
        return f"{self.action} {self.object_id}"
