from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Func

from apps.org import models as org
from common.models import TenantModel


class Person(TenantModel):
    """Anyone who works here. `workforce_type` lets contract workers join later (CLMS)
    without a second people table."""

    class WorkforceType(models.TextChoices):
        EMPLOYEE = "employee"
        TRAINEE = "trainee"
        APPRENTICE = "apprentice"
        FIXED_TERM = "fixed_term"
        CONTRACT = "contract"
        CONSULTANT = "consultant"

    class Status(models.TextChoices):
        ACTIVE = "active"
        NOTICE = "notice"
        EXITED = "exited"

    employee_code = models.CharField(max_length=30)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, blank=True)
    workforce_type = models.CharField(max_length=12, choices=WorkforceType.choices, default=WorkforceType.EMPLOYEE)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE)
    joined_on = models.DateField(null=True, blank=True)
    exited_on = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "people"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "employee_code"], name="uniq_employee_code_per_tenant")
        ]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def __str__(self):
        return f"{self.employee_code} {self.full_name}"


class Employment(TenantModel):
    """One job period for a person. A change of job closes the open period and opens a new
    one, so history is kept. The database forbids two periods of one person overlapping."""

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="employments")
    designation = models.ForeignKey(org.Designation, on_delete=models.PROTECT)
    grade = models.ForeignKey(org.Grade, on_delete=models.PROTECT, null=True, blank=True)
    plant = models.ForeignKey(org.Plant, on_delete=models.PROTECT)
    org_unit = models.ForeignKey(org.OrgUnit, on_delete=models.PROTECT, null=True, blank=True)
    cost_centre = models.ForeignKey(org.CostCentre, on_delete=models.PROTECT, null=True, blank=True)
    manager = models.ForeignKey(Person, on_delete=models.PROTECT, null=True, blank=True, related_name="reports")
    default_shift = models.CharField(max_length=4, blank=True, help_text="SS, MS or GS")
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True, help_text="Exclusive; empty means current.")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_to__gt=F("valid_from")),
                name="employment_period_is_forward",
            ),
            ExclusionConstraint(
                name="employment_no_overlap",
                expressions=[
                    ("tenant", RangeOperators.EQUAL),
                    ("person", RangeOperators.EQUAL),
                    (
                        Func(
                            F("valid_from"),
                            F("valid_to"),
                            RangeBoundary(),
                            function="daterange",
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]
