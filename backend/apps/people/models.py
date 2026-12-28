import uuid
from pathlib import PurePosixPath

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Func

from apps.org import models as org
from apps.shifts import models as shifts
from common.fields import EncryptedCharField
from common.models import TenantModel


def photo_path(instance, filename):
    """Random name inside the company's own folder."""
    ext = PurePosixPath(filename).suffix.lower()
    return f"photos/{instance.tenant_id}/{instance.id}/{uuid.uuid4().hex}{ext}"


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
    photo = models.FileField(upload_to=photo_path, max_length=255, blank=True)
    joined_on = models.DateField(null=True, blank=True)
    exited_on = models.DateField(null=True, blank=True)
    probation_ends = models.DateField(null=True, blank=True)
    middle_name = models.CharField(max_length=120, blank=True)
    display_name = models.CharField(max_length=120, blank=True)
    work_email = models.EmailField(blank=True)
    work_phone = models.CharField(max_length=20, blank=True)
    marital_status = models.CharField(max_length=20, blank=True)
    nationality = models.CharField(max_length=120, blank=True)
    mother_tongue = models.CharField(max_length=120, blank=True)
    home_state = models.CharField(max_length=120, blank=True)
    tshirt_size = models.CharField(max_length=10, blank=True)
    personal_email = models.EmailField(blank=True)
    current_address = models.TextField(blank=True)
    permanent_address = models.TextField(blank=True)
    previous_job_title = models.CharField(max_length=120, blank=True)
    interests = models.CharField(max_length=120, blank=True)
    professional_summary = models.TextField(blank=True)
    reports_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="direct_reports"
    )

    class Meta:
        verbose_name_plural = "people"
        constraints = [
            models.UniqueConstraint(fields=["tenant", "employee_code"], name="uniq_employee_code_per_tenant")
        ]

    @property
    def full_name(self):
        return " ".join(x for x in (self.first_name, self.middle_name, self.last_name) if x)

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
    shift = models.ForeignKey(shifts.Shift, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    rotation_pattern = models.ForeignKey(
        shifts.RotationPattern, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    rotation_start = models.DateField(
        null=True, blank=True, help_text="The week of this date is the first step of the rotation pattern."
    )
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


class PersonContact(TenantModel):
    """A phone, email, address or emergency contact for a person."""

    class Kind(models.TextChoices):
        MOBILE = "mobile"
        EMAIL = "email"
        ADDRESS_CURRENT = "address_current"
        ADDRESS_PERMANENT = "address_permanent"
        EMERGENCY = "emergency"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="contacts")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    value = models.TextField(help_text="Number, email address or address text.")
    contact_name = models.CharField(max_length=120, blank=True, help_text="Emergency contacts only.")
    relation = models.CharField(max_length=60, blank=True)
    is_primary = models.BooleanField(default=False)


class PersonStatutory(TenantModel):
    """Government identifiers used for payroll compliance. One row per person."""

    person = models.OneToOneField(Person, on_delete=models.CASCADE, related_name="statutory")
    pan = EncryptedCharField(max_length=10, blank=True)
    uan = EncryptedCharField(max_length=12, blank=True)
    pf_number = EncryptedCharField(max_length=30, blank=True)
    esi_number = EncryptedCharField(max_length=17, blank=True)
    aadhaar_name = EncryptedCharField(
        max_length=120, blank=True, help_text="Name as printed on Aadhaar. The Aadhaar number is not stored."
    )
    aadhaar_dob = EncryptedCharField(max_length=10, blank=True, help_text="Date of birth on Aadhaar, as YYYY-MM-DD.")

    class Meta:
        verbose_name_plural = "person statutory details"


class PersonBankAccount(TenantModel):
    """Where salary is paid. The API never returns the full account number."""

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="bank_accounts")
    holder_name = models.CharField(max_length=120)
    bank_name = models.CharField(max_length=120)
    account_number = EncryptedCharField(max_length=18)
    ifsc = models.CharField(max_length=11)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["person"], condition=models.Q(is_primary=True), name="one_primary_account_per_person"
            ),
        ]


def document_path(instance, filename):
    """Random name inside the company's own folder: the uploaded name is never used on disk."""
    ext = PurePosixPath(filename).suffix.lower()
    return f"documents/{instance.person.tenant_id}/{instance.person_id}/{uuid.uuid4().hex}{ext}"


class PersonDocument(TenantModel):
    """A scanned or uploaded paper about a person (offer letter, ID proof, certificate).
    Files are private: they are only ever served through an API call that checks permission."""

    class DocType(models.TextChoices):
        OFFER_LETTER = "offer_letter", "Offer letter"
        APPOINTMENT_LETTER = "appointment_letter", "Appointment letter"
        ID_PROOF = "id_proof", "ID proof"
        ADDRESS_PROOF = "address_proof", "Address proof"
        EDUCATION = "education", "Education certificate"
        EXPERIENCE = "experience", "Experience letter"
        MEDICAL = "medical", "Medical or fitness certificate"
        OTHER = "other", "Other"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=30, choices=DocType.choices)
    title = models.CharField(max_length=150)
    file = models.FileField(upload_to=document_path, max_length=255)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()
    expires_on = models.DateField(null=True, blank=True)
    uploaded_by_id = models.UUIDField(null=True, blank=True)
    review_status = models.CharField(max_length=10, default="pending")  # pending, verified, rejected
    review_note = models.CharField(max_length=300, blank=True)
    reviewed_by_id = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)


class Resignation(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"
        WITHDRAWN = "withdrawn"

    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="resignations")
    last_working_day = models.DateField()
    reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by_id = models.UUIDField()
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "person"], condition=models.Q(status="pending"), name="uniq_open_resignation"
            )
        ]
