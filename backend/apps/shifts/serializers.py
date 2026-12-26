import re

from rest_framework import serializers

from .models import RotationPattern, Shift


class ShiftSerializer(serializers.ModelSerializer):
    ends_next_day = serializers.BooleanField(read_only=True)

    class Meta:
        model = Shift
        fields = ["id", "code", "name", "start_time", "end_time", "ends_next_day", "colour", "is_active"]

    def validate_code(self, value):
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{1,6}", value):
            raise serializers.ValidationError("Use 1 to 6 letters or digits, like SS or N1.")
        others = Shift.objects.exclude(pk=self.instance.pk) if self.instance else Shift.objects.all()
        if others.filter(code=value).exists():
            raise serializers.ValidationError("This shift code is already in use.")
        return value

    def validate_colour(self, value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise serializers.ValidationError("Use a colour like #e0a100.")
        return value.lower()

    def validate(self, data):
        start = data.get("start_time", self.instance.start_time if self.instance else None)
        end = data.get("end_time", self.instance.end_time if self.instance else None)
        if (start is None) != (end is None):
            raise serializers.ValidationError({"end_time": "Enter both the start and the end time, or neither."})
        return data


class PatternSerializer(serializers.ModelSerializer):
    steps = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=12, write_only=True)
    step_shifts = serializers.SerializerMethodField()

    class Meta:
        model = RotationPattern
        fields = ["id", "name", "is_active", "steps", "step_shifts"]

    def get_step_shifts(self, pattern):
        return [{"id": str(s.shift_id), "code": s.shift.code, "colour": s.shift.colour} for s in pattern.steps.all()]

    def validate_name(self, value):
        value = value.strip()
        others = (
            RotationPattern.objects.exclude(pk=self.instance.pk) if self.instance else RotationPattern.objects.all()
        )
        if others.filter(name=value).exists():
            raise serializers.ValidationError("A pattern with this name already exists.")
        return value

    def validate_steps(self, ids):
        found = {s.pk: s for s in Shift.objects.filter(pk__in=ids)}  # row-level security limits this to the company
        missing = [i for i in ids if i not in found]
        if missing:
            raise serializers.ValidationError("One of the shifts does not exist.")
        return [found[i] for i in ids]
