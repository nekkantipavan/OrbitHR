from django.db import models

from apps.people.models import Person
from common.models import TenantModel


class ExpenseClaim(TenantModel):
    """Money a person spent for the company. Entered for them, decided by someone else, then marked paid."""

    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"
        PAID = "paid"

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="expense_claims")
    spent_on = models.DateField()
    category = models.CharField(max_length=60)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by_id = models.UUIDField()
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-spent_on", "-created_at"]
