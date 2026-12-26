from django.db import models

from common.models import BaseModel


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
