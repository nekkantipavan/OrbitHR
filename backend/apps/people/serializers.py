from rest_framework import serializers

from apps.org.models import Designation, Grade, OrgUnit, Plant
from apps.shifts.models import RotationPattern, Shift

from .models import Employment, Person


class CurrentJobSerializer(serializers.ModelSerializer):
    designation = serializers.CharField(source="designation.name")
    plant = serializers.CharField(source="plant.name")
    department = serializers.CharField(source="org_unit.name", default=None)
    shift = serializers.SerializerMethodField()
    rotation_pattern = serializers.SerializerMethodField()

    class Meta:
        model = Employment
        fields = ["designation", "plant", "department", "shift", "rotation_pattern", "rotation_start", "valid_from"]

    def get_shift(self, job):
        s = job.shift
        return {"id": str(s.id), "code": s.code, "name": s.name, "colour": s.colour} if s else None

    def get_rotation_pattern(self, job):
        p = job.rotation_pattern
        return {"id": str(p.id), "name": p.name} if p else None


class PersonSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    current_job = serializers.SerializerMethodField()
    reports_to = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all(), allow_null=True, required=False)
    direct_reports = serializers.SerializerMethodField()
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = Person
        fields = [
            "id",
            "employee_code",
            "first_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "workforce_type",
            "status",
            "joined_on",
            "probation_ends",
            "middle_name",
            "display_name",
            "work_email",
            "work_phone",
            "marital_status",
            "nationality",
            "mother_tongue",
            "home_state",
            "tshirt_size",
            "personal_email",
            "current_address",
            "permanent_address",
            "previous_job_title",
            "interests",
            "professional_summary",
            "reports_to",
            "direct_reports",
            "has_photo",
            "current_job",
        ]
        read_only_fields = ["status"]

    def validate_employee_code(self, value):
        # Row-level security limits this lookup to the current company.
        others = Person.objects.exclude(pk=self.instance.pk) if self.instance else Person.objects.all()
        if others.filter(employee_code=value).exists():
            raise serializers.ValidationError("This employee code is already in use.")
        return value

    def validate_reports_to(self, value):
        if value and self.instance and value.pk == self.instance.pk:
            raise serializers.ValidationError("Someone cannot report to themselves.")
        return value

    def get_has_photo(self, person):
        return bool(person.photo)

    def get_direct_reports(self, person):
        return person.direct_reports.exclude(status="exited").count()

    def to_representation(self, person):
        data = super().to_representation(person)
        boss = person.reports_to
        data["reports_to"] = {"id": str(boss.id), "name": boss.full_name} if boss else None
        return data

    def get_current_job(self, person):
        jobs = getattr(person, "open_jobs", None)
        return CurrentJobSerializer(jobs[0]).data if jobs else None


class ChangeEmploymentSerializer(serializers.Serializer):
    effective_from = serializers.DateField()
    designation = serializers.PrimaryKeyRelatedField(queryset=Designation.objects.all())
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all())
    org_unit = serializers.PrimaryKeyRelatedField(queryset=OrgUnit.objects.all(), required=False, allow_null=True)
    grade = serializers.PrimaryKeyRelatedField(queryset=Grade.objects.all(), required=False, allow_null=True)
    shift = serializers.PrimaryKeyRelatedField(
        queryset=Shift.objects.filter(is_active=True), required=False, allow_null=True
    )
    rotation_pattern = serializers.PrimaryKeyRelatedField(
        queryset=RotationPattern.objects.filter(is_active=True), required=False, allow_null=True
    )
    rotation_start = serializers.DateField(required=False, allow_null=True)

    def validate(self, data):
        if data.get("shift") and data.get("rotation_pattern"):
            raise serializers.ValidationError({"shift": "Choose one fixed shift or a rotation pattern, not both."})
        if data.get("rotation_pattern") and not data.get("rotation_start"):
            raise serializers.ValidationError({"rotation_start": "Say which week the pattern starts from."})
        if data.get("rotation_start") and not data.get("rotation_pattern"):
            raise serializers.ValidationError({"rotation_pattern": "Choose the rotation pattern."})
        return data
