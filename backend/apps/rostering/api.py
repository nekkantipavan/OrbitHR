from datetime import date

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.accounts.scope import require_plant
from apps.core import audit
from apps.org.models import Plant
from apps.people.models import Person
from apps.people.selectors import get_visible_person
from apps.shifts.models import Shift

from . import services
from .models import RosterOverride


def shift_json(shift):
    return {"id": str(shift.id), "code": shift.code, "colour": shift.colour} if shift else None


class RosterView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "roster.view"}

    def get(self, request):
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
            raw = request.query_params.get("week")
            week = serializers.DateField().run_validation(raw) if raw else date.today()
        except serializers.ValidationError:
            return Response({"detail": "Give a plant and, optionally, a week as YYYY-MM-DD."}, status=400)
        require_plant(request.user, plant_id)
        plant = get_object_or_404(Plant, pk=plant_id)
        data = services.weekly_roster(plant.id, week)
        return Response(
            {
                "plant": {"id": str(plant.id), "name": plant.name},
                "week_start": data["week_start"],
                "days": data["days"],
                "shifts": [shift_json(s) | {"name": s.name} for s in Shift.objects.filter(is_active=True)],
                "rows": [
                    {
                        "person": {
                            "id": str(r["person"].id),
                            "employee_code": r["person"].employee_code,
                            "name": r["person"].full_name,
                        },
                        "designation": r["designation"],
                        "days": [
                            {
                                "date": c["date"],
                                "shift": shift_json(c["shift"]),
                                "source": c["source"],
                                "in_plant": c["in_plant"],
                            }
                            for c in r["days"]
                        ],
                    }
                    for r in data["rows"]
                ],
            }
        )


class OverrideSerializer(serializers.Serializer):
    person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all())
    date = serializers.DateField()
    shift = serializers.PrimaryKeyRelatedField(queryset=Shift.objects.filter(is_active=True), allow_null=True)
    reason = serializers.CharField(max_length=200, required=False, allow_blank=True)


class OverrideView(APIView):
    """PUT sets one day for one person (shift null means a day off); DELETE puts them back on their schedule."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"PUT": "roster.manage", "DELETE": "roster.manage"}

    @transaction.atomic
    def put(self, request):
        data = OverrideSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        person, day, shift = data.validated_data["person"], data.validated_data["date"], data.validated_data["shift"]
        get_visible_person(request.user, person.id)
        if services.job_on(list(services.jobs_between(day, day, person=person)), day) is None:
            raise serializers.ValidationError({"date": "This person has no job on that date."})
        RosterOverride.objects.update_or_create(
            person=person, date=day, defaults={"shift": shift, "reason": data.validated_data.get("reason", "")}
        )
        audit.record(
            actor=request.user,
            action="roster.override.set",
            object_type="people.person",
            object_id=person.id,
            changes={"date": day.isoformat(), "shift": shift.code if shift else "off"},
        )
        return Response({"person": str(person.id), "date": day, "shift": shift_json(shift)})

    @transaction.atomic
    def delete(self, request):
        try:
            person_id = serializers.UUIDField().run_validation(request.query_params.get("person"))
            day = serializers.DateField().run_validation(request.query_params.get("date"))
        except serializers.ValidationError:
            return Response({"detail": "Give person and date."}, status=status.HTTP_400_BAD_REQUEST)
        get_visible_person(request.user, person_id)
        override = get_object_or_404(RosterOverride, person_id=person_id, date=day)
        audit.record(
            actor=request.user,
            action="roster.override.clear",
            object_type="people.person",
            object_id=person_id,
            changes={"date": day.isoformat()},
        )
        override.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
