from rest_framework import serializers

from apps.org.models import Designation, Grade, OrgUnit, Plant

from .models import Employment, Person


class CurrentJobSerializer(serializers.ModelSerializer):
    designation = serializers.CharField(source="designation.name")
    plant = serializers.CharField(source="plant.name")
    department = serializers.CharField(source="org_unit.name", default=None)

    class Meta:
        model = Employment
        fields = ["designation", "plant", "department", "default_shift", "valid_from"]


class PersonSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    current_job = serializers.SerializerMethodField()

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
            "current_job",
        ]
        read_only_fields = ["status"]

    def validate_employee_code(self, value):
        # Row-level security limits this lookup to the current company.
        others = Person.objects.exclude(pk=self.instance.pk) if self.instance else Person.objects.all()
        if others.filter(employee_code=value).exists():
            raise serializers.ValidationError("This employee code is already in use.")
        return value

    def get_current_job(self, person):
        jobs = getattr(person, "open_jobs", None)
        return CurrentJobSerializer(jobs[0]).data if jobs else None


class ChangeEmploymentSerializer(serializers.Serializer):
    effective_from = serializers.DateField()
    designation = serializers.PrimaryKeyRelatedField(queryset=Designation.objects.all())
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all())
    org_unit = serializers.PrimaryKeyRelatedField(queryset=OrgUnit.objects.all(), required=False, allow_null=True)
    grade = serializers.PrimaryKeyRelatedField(queryset=Grade.objects.all(), required=False, allow_null=True)
    default_shift = serializers.ChoiceField(choices=["SS", "MS", "GS"], required=False, allow_blank=True)
