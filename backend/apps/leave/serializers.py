from decimal import Decimal

from rest_framework import serializers

from apps.org.models import Plant
from apps.people.models import Person

from .models import Holiday, LeaveRequest, LeaveType


def one(value) -> str | None:
    """Days as text with one decimal place, so 3 and 3.0 read the same everywhere."""
    return None if value is None else format(value, ".1f")


class LeaveTypeSerializer(serializers.ModelSerializer):
    annual_days = serializers.DecimalField(
        max_digits=5, decimal_places=1, min_value=0, max_value=366, allow_null=True, required=False
    )

    max_days_per_request = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=Decimal("0.5"), max_value=366, allow_null=True, required=False
    )
    carry_forward_max = serializers.DecimalField(
        max_digits=4, decimal_places=1, min_value=0, max_value=366, required=False
    )
    notice_days = serializers.IntegerField(min_value=0, max_value=365, required=False)

    class Meta:
        model = LeaveType
        fields = [
            "id",
            "code",
            "name",
            "is_paid",
            "annual_days",
            "is_active",
            "notice_days",
            "max_days_per_request",
            "reason_required",
            "allowed_in_probation",
            "carry_forward_max",
            "accrual",
        ]
        read_only_fields = ["id"]

    def validate_code(self, value):
        value = value.strip().upper()
        if self.instance is not None:
            if value != self.instance.code:
                raise serializers.ValidationError("A leave type's code cannot change.")
            return value
        if LeaveType.objects.filter(code=value).exists():
            raise serializers.ValidationError("A leave type with this code already exists.")
        return value


class HolidaySerializer(serializers.ModelSerializer):
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all(), allow_null=True, required=False)
    plant_name = serializers.CharField(source="plant.name", read_only=True, default=None)

    class Meta:
        model = Holiday
        fields = ["id", "date", "name", "plant", "plant_name"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        if Holiday.objects.filter(date=attrs["date"], plant=attrs.get("plant")).exists():
            where = "this plant" if attrs.get("plant") else "all plants"
            raise serializers.ValidationError({"date": f"There is already a holiday on this date for {where}."})
        return attrs


class LeaveRequestCreateSerializer(serializers.Serializer):
    person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all())
    leave_type = serializers.PrimaryKeyRelatedField(queryset=LeaveType.objects.all())
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    half_day = serializers.BooleanField(default=False)
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


def leave_request_json(req: LeaveRequest) -> dict:
    return {
        "id": str(req.id),
        "person": {"id": str(req.person_id), "employee_code": req.person.employee_code, "name": req.person.full_name},
        "leave_type": {"id": str(req.leave_type_id), "code": req.leave_type.code, "name": req.leave_type.name},
        "start_date": req.start_date,
        "end_date": req.end_date,
        "half_day": req.half_day,
        "days": one(req.days),
        "reason": req.reason,
        "status": req.status,
        "requested_by_id": str(req.requested_by_id),
        "decided_by_id": str(req.decided_by_id) if req.decided_by_id else None,
        "decided_at": req.decided_at,
        "decision_note": req.decision_note,
    }
