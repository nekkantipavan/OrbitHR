"""Company equipment given to employees: laptops, phones, ID cards, tools. Issued when someone joins, taken back when
they leave. This is a register of who holds what, not a full asset-management system."""

from django.db import models
from django.db.models import Q

from apps.people.models import Person
from common.models import TenantModel


class Asset(TenantModel):
    tag = models.CharField(max_length=40)
    kind = models.CharField(max_length=60)
    make_model = models.CharField(max_length=120, blank=True)
    serial_no = models.CharField(max_length=80, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    is_retired = models.BooleanField(default=False)

    class Meta:
        ordering = ["tag"]
        constraints = [models.UniqueConstraint(fields=["tenant", "tag"], name="uniq_asset_tag")]


class AssetIssue(TenantModel):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="issues")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="asset_issues")
    issued_on = models.DateField()
    returned_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    condition_back = models.CharField(max_length=300, blank=True)
    issued_by_id = models.UUIDField()
    returned_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_on", "-created_at"]
        constraints = [
            # an asset is with at most one person at a time
            models.UniqueConstraint(fields=["asset"], condition=Q(returned_on__isnull=True), name="one_open_issue"),
        ]
