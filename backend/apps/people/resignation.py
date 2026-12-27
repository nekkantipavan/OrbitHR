"""An employee asks to leave; someone else agrees the last working day, which puts them on notice."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.core import audit

from . import services
from .models import Person, Resignation
from .selectors import visible_people

Status = Resignation.Status


class Ask(serializers.Serializer):
    last_working_day = serializers.DateField()
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class Decide(serializers.Serializer):
    approve = serializers.BooleanField()
    last_working_day = serializers.DateField(required=False)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


def _json(r: Resignation) -> dict:
    return {
        "id": str(r.id),
        "person": {"id": str(r.person_id), "employee_code": r.person.employee_code, "name": r.person.full_name},
        "last_working_day": r.last_working_day,
        "reason": r.reason,
        "status": r.status,
        "decision_note": r.decision_note,
        "created_at": r.created_at,
    }


def _audit(request, action, row, **changes):
    audit.record(actor=request.user, action=action, object_type="people.resignation", object_id=row.id, changes=changes)


def _me(user) -> Person:
    if not user.person_id:
        raise NotFound("This login is not linked to an employee.")
    return get_object_or_404(Person, pk=user.person_id)


class MyResignation(APIView):
    """No permission: it only ever touches the signed-in employee."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        row = Resignation.objects.filter(person=_me(request.user)).select_related("person").order_by("-created_at")
        return Response({"latest": _json(row[0]) if row else None})

    @transaction.atomic
    def post(self, request):
        person = _me(request.user)
        data = Ask(data=request.data)
        data.is_valid(raise_exception=True)
        if data.validated_data["last_working_day"] < timezone.localdate():
            raise serializers.ValidationError({"last_working_day": "Choose today or a later day."})
        if person.status != Person.Status.ACTIVE:
            raise serializers.ValidationError({"detail": "You are already serving notice or have left."})
        if Resignation.objects.filter(person=person, status=Status.PENDING).exists():
            raise serializers.ValidationError({"detail": "A resignation is already waiting for a decision."})
        row = Resignation.objects.create(person=person, requested_by_id=request.user.id, **data.validated_data)
        _audit(request, "people.resignation.ask", row, last_working_day=str(row.last_working_day))
        return Response(_json(row), status=201)


class MyResignationWithdraw(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        row = Resignation.objects.select_for_update().filter(person=_me(request.user), status=Status.PENDING).first()
        if row is None:
            raise serializers.ValidationError({"detail": "Nothing is waiting to be withdrawn."})
        row.status = Status.WITHDRAWN
        row.save(update_fields=["status", "updated_at"])
        _audit(request, "people.resignation.withdraw", row)
        return Response(_json(row))


class ResignationList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "people.manage"}

    def get(self, request):
        rows = Resignation.objects.filter(person_id__in=visible_people(request.user).values("pk"))
        return Response([_json(r) for r in rows.select_related("person").order_by("-created_at")[:200]])


class ResignationDecide(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "people.manage"}

    @transaction.atomic
    def post(self, request, pk):
        rows = Resignation.objects.filter(person_id__in=visible_people(request.user).values("pk"))
        row = get_object_or_404(rows.select_for_update(), pk=pk)
        data = Decide(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        if row.status != Status.PENDING:
            raise serializers.ValidationError({"detail": "This has already been decided or withdrawn."})
        if request.user.person_id == row.person_id or request.user.id == row.requested_by_id:
            raise PermissionDenied("Someone else has to decide your resignation.")
        if v["approve"]:
            row.last_working_day = v.get("last_working_day") or row.last_working_day
            try:
                services.end_employment(row.person, last_working_day=row.last_working_day, today=timezone.localdate())
            except services.EmploymentError as exc:
                raise serializers.ValidationError({"detail": str(exc)}) from exc
        row.status = Status.APPROVED if v["approve"] else Status.REJECTED
        row.decided_by_id = request.user.id
        row.decided_at = timezone.now()
        row.decision_note = v["note"]
        row.save()
        _audit(request, "people.resignation.decide", row, approved=v["approve"])
        return Response(_json(row))
