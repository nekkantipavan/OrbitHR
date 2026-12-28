from datetime import timedelta

from rest_framework import serializers

from apps.org.models import Plant
from apps.people.models import Person
from apps.rostering import services as roster

from .models import AttendancePolicy, Badge, Device, Regularisation


class DeviceSerializer(serializers.ModelSerializer):
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all())
    plant_name = serializers.CharField(source="plant.name", read_only=True)

    class Meta:
        model = Device
        fields = ["id", "code", "name", "plant", "plant_name", "is_active", "last_seen_at", "kind", "location", "notes"]
        read_only_fields = ["id", "last_seen_at"]

    def validate_code(self, value):
        value = value.strip()
        if self.instance is not None:
            if value != self.instance.code:
                raise serializers.ValidationError("A device's code cannot change; the gateway token uses it.")
            return value
        if Device.objects.filter(code=value).exists():
            raise serializers.ValidationError("A device with this code already exists.")
        return value


# the working-time limits and the range each may take
LIMITS = {
    "weekly_hours": (24, 84),
    "daily_hours": (4, 16),
    "days_in_row": (5, 30),
    "rest_hours": (0, 16),
    "quarter_overtime_hours": (0, 500),
}


class PolicySerializer(serializers.ModelSerializer):
    daily_hours = serializers.DecimalField(max_digits=4, decimal_places=1, coerce_to_string=False, required=False)

    class Meta:
        model = AttendancePolicy
        fields = [
            "grace_minutes",
            "half_day_minutes",
            "full_day_minutes",
            "overtime_after_minutes",
            "allow_biometric",
            "allow_rfid",
            "allow_qr",
            *LIMITS,
        ]

    def validate(self, attrs):
        for name, (low, high) in LIMITS.items():
            if name in attrs and not low <= attrs[name] <= high:
                raise serializers.ValidationError({name: f"Must be between {low} and {high}."})
        current = {f: getattr(self.instance, f) for f in self.fields} if self.instance else {}
        merged = {**current, **attrs}
        for name, value in ((n, v) for n, v in merged.items() if n not in LIMITS and not n.startswith("allow_")):
            if value < 0 or value > 1440:
                raise serializers.ValidationError({name: "Must be between 0 and 1440 minutes."})
        if merged["half_day_minutes"] > merged["full_day_minutes"]:
            raise serializers.ValidationError({"half_day_minutes": "A half day cannot be longer than a full day."})
        return attrs


class BadgeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Badge
        fields = ["id", "badge_id", "is_active", "created_at"]
        read_only_fields = ["id", "is_active", "created_at"]

    def validate_badge_id(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the badge or card number.")
        if Badge.objects.filter(badge_id=value, is_active=True).exists():
            raise serializers.ValidationError("This badge is already in use. Stop it on its current holder first.")
        return value


class RegularisationCreateSerializer(serializers.Serializer):
    person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all())
    date = serializers.DateField()
    requested_in = serializers.DateTimeField()
    requested_out = serializers.DateTimeField()
    reason = serializers.CharField(max_length=300)

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError("Say why the day needs correcting.")
        return value.strip()

    def validate(self, attrs):
        if attrs["requested_out"] <= attrs["requested_in"]:
            raise serializers.ValidationError({"requested_out": "Out time must be after in time."})
        if attrs["requested_out"] - attrs["requested_in"] > timedelta(hours=24):
            raise serializers.ValidationError({"requested_out": "A day cannot be longer than 24 hours."})
        person, day = attrs["person"], attrs["date"]
        if roster.job_on(list(roster.jobs_between(day, day, person=person)), day) is None:
            raise serializers.ValidationError({"date": "This person has no job on that date."})
        if Regularisation.objects.filter(person=person, date=day, status=Regularisation.Status.PENDING).exists():
            raise serializers.ValidationError({"date": "There is already an open request for this person and day."})
        return attrs


def regularisation_json(reg: Regularisation) -> dict:
    return {
        "id": str(reg.id),
        "person": {"id": str(reg.person_id), "employee_code": reg.person.employee_code, "name": reg.person.full_name},
        "date": reg.date,
        "requested_in": reg.requested_in,
        "requested_out": reg.requested_out,
        "reason": reg.reason,
        "status": reg.status,
        "requested_by_id": str(reg.requested_by_id),
        "decided_by_id": str(reg.decided_by_id) if reg.decided_by_id else None,
        "decided_at": reg.decided_at,
        "decision_note": reg.decision_note,
    }
