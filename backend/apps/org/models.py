from django.db import models

from common.models import TenantModel


class LegalEntity(TenantModel):
    name = models.CharField(max_length=200)
    pan = models.CharField(max_length=10, blank=True)
    tan = models.CharField(max_length=10, blank=True)
    pf_code = models.CharField(max_length=30, blank=True)
    esi_code = models.CharField(max_length=30, blank=True)
    gstin = models.CharField(max_length=15, blank=True)

    class Meta:
        verbose_name_plural = "legal entities"

    def __str__(self):
        return self.name


class Plant(TenantModel):
    legal_entity = models.ForeignKey(LegalEntity, on_delete=models.PROTECT, related_name="plants")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=200)
    state = models.CharField(max_length=60, blank=True, help_text="Drives Professional Tax and LWF rules.")
    address = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    geofence_m = models.PositiveIntegerField(null=True, blank=True, help_text="Punch radius in metres.")
    mobile_checkin = models.BooleanField(default=False, help_text="Allow punching from a phone inside the radius.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_plant_code_per_tenant")]

    def __str__(self):
        return self.name


class OrgUnit(TenantModel):
    """A department, section or production line. Units nest through `parent`."""

    class Kind(models.TextChoices):
        DEPARTMENT = "department"
        SECTION = "section"
        LINE = "line"

    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="org_units", null=True, blank=True)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, related_name="children", null=True, blank=True)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=200)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_orgunit_code_per_tenant")]

    def __str__(self):
        return self.name


class CostCentre(TenantModel):
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=200)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_costcentre_code_per_tenant")]

    def __str__(self):
        return self.name


class Designation(TenantModel):
    name = models.CharField(max_length=120)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_designation_per_tenant")]

    def __str__(self):
        return self.name


class Grade(TenantModel):
    name = models.CharField(max_length=60)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_grade_per_tenant")]

    def __str__(self):
        return self.name


class ApprovalPolicy(TenantModel):
    """How many days a kind of request may wait for a decision before it counts as overdue."""

    kind = models.CharField(max_length=20)
    sla_days = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "kind"], name="uniq_approval_policy_per_tenant")]
