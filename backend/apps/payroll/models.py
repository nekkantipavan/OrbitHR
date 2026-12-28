from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Func

from apps.org.models import Plant
from apps.people.models import Person
from common.models import TenantModel


class PayComponent(TenantModel):
    """One heading on a payslip (basic, HRA, canteen...). Companies define their own."""

    class Kind(models.TextChoices):
        EARNING = "earning"
        DEDUCTION = "deduction"

    code = models.CharField(max_length=20)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    pf_wage = models.BooleanField(default=False, help_text="Counts towards the wage Provident Fund is worked on.")
    esi_wage = models.BooleanField(default=False, help_text="Counts towards the wage ESI is worked on.")
    prorate = models.BooleanField(default=True, help_text="Reduced for unpaid days. Switch off for fixed amounts.")
    sort_order = models.PositiveSmallIntegerField(default=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="uniq_paycomponent_code_per_tenant")]
        ordering = ["sort_order", "code"]


class SalaryAssignment(TenantModel):
    """A person's monthly salary for a period. A revision closes the open period and opens a new one."""

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="salaries")
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True, help_text="Exclusive; empty means current.")
    pf_applicable = models.BooleanField(default=True)
    esi_applicable = models.BooleanField(default=True)
    pt_applicable = models.BooleanField(default=True)

    class Meta:
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_to__gt=F("valid_from")),
                name="salary_period_is_forward",
            ),
            ExclusionConstraint(
                name="salary_no_overlap",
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


class SalaryLine(TenantModel):
    """The monthly amount of one component in a salary, for a fully paid month."""

    assignment = models.ForeignKey(SalaryAssignment, on_delete=models.CASCADE, related_name="lines")
    component = models.ForeignKey(PayComponent, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assignment", "component"], name="one_line_per_component")]


class SalaryStructure(TenantModel):
    """A named pay pattern (for example 'Operator grade A') a person's salary can start from. Copied, not linked."""

    name = models.CharField(max_length=80)
    pf_applicable = models.BooleanField(default=True)
    esi_applicable = models.BooleanField(default=True)
    pt_applicable = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="uniq_salarystructure_name")]


class SalaryStructureLine(TenantModel):
    structure = models.ForeignKey(SalaryStructure, on_delete=models.CASCADE, related_name="lines")
    component = models.ForeignKey(PayComponent, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Set when the amount is a share of another line.",
    )
    percent_of = models.ForeignKey(PayComponent, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["structure", "component"], name="one_structure_line_per_component")
        ]


class StatutoryRule(TenantModel):
    """A dated version of a pay rule (PF, ESI, Professional Tax, Overtime, Labour Welfare Fund). Rates and slabs change,
    so they are data a company can add a new version of, never code."""

    class Kind(models.TextChoices):
        PF = "pf"
        ESI = "esi"
        PT = "pt"
        OT = "ot"
        LWF = "lwf"
        BONUS = "bonus"
        GRATUITY = "gratuity"
        TDS = "tds"
        TDS_OLD = "tds_old"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    state = models.CharField(
        max_length=60, blank=True, help_text="Professional Tax and Labour Welfare Fund: the plant's state."
    )
    effective_from = models.DateField(help_text="First of a month.")
    rules = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "kind", "state", "effective_from"], name="uniq_statutory_version")
        ]
        ordering = ["kind", "state", "-effective_from"]


class PayrollRun(TenantModel):
    """One month's pay for one plant. Drafts can be rebuilt; an approved run is frozen."""

    class Status(models.TextChoices):
        DRAFT = "draft"
        APPROVED = "approved"

    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_by_id = models.UUIDField()
    generated_by_id = models.UUIDField(null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    approved_by_id = models.UUIDField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    summary = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "year", "month", "plant"], name="one_run_per_plant_month"),
            models.CheckConstraint(condition=models.Q(month__gte=1, month__lte=12), name="run_month_1_to_12"),
        ]
        ordering = ["-year", "-month"]


class Payslip(TenantModel):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="payslips")
    days_in_month = models.PositiveSmallIntegerField()
    paid_days = models.DecimalField(max_digits=4, decimal_places=1)
    lop_days = models.DecimalField(max_digits=4, decimal_places=1)
    gross = models.DecimalField(max_digits=12, decimal_places=2)
    deductions = models.DecimalField(max_digits=12, decimal_places=2)
    net = models.DecimalField(max_digits=12, decimal_places=2)
    employer_cost = models.DecimalField(
        max_digits=12, decimal_places=2, help_text="Employer PF, ESI and Labour Welfare Fund."
    )
    snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "person"], name="one_payslip_per_person_run")]


class PayslipLine(TenantModel):
    class Kind(models.TextChoices):
        EARNING = "earning"
        DEDUCTION = "deduction"
        EMPLOYER = "employer"

    payslip = models.ForeignKey(Payslip, on_delete=models.CASCADE, related_name="lines")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    basis = models.CharField(max_length=120, blank=True, help_text="How the amount was reached, in words.")
    sort_order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "code"]


class Loan(TenantModel):
    """A loan or salary advance, taken back from pay in monthly instalments. How much has been repaid is worked
    out from the payslips of approved runs, never stored."""

    class Status(models.TextChoices):
        ACTIVE = "active"
        CANCELLED = "cancelled"

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="loans")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    instalment = models.DecimalField(max_digits=12, decimal_places=2)
    starts_on = models.DateField(help_text="First of the month of the first instalment.")
    note = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_by_id = models.UUIDField()

    class Meta:
        ordering = ["starts_on", "created_at"]


class TaxDeclaration(TenantModel):
    """A person's income tax choice for one financial year: the new regime, or the old regime with the investments
    they declare. `year` is the year the financial year starts in (2024 for 2024-25). The sections and their limits
    come from the company's old regime rule, not from code."""

    class Regime(models.TextChoices):
        NEW = "new"
        OLD = "old"

    person = models.ForeignKey("people.Person", on_delete=models.CASCADE, related_name="tax_declarations")
    year = models.PositiveSmallIntegerField()
    regime = models.CharField(max_length=3, choices=Regime.choices, default=Regime.NEW)
    deductions = models.JSONField(default=dict, blank=True, help_text="Section to declared amount.")
    updated_by_id = models.UUIDField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "year"], name="one_tax_declaration_per_year")]
