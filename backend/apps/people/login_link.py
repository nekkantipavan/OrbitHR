"""Which login belongs to which employee. HR picks it; it is what lets staff see their own leave and payslips."""

from django.db import transaction
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import PermissionByMethod
from apps.core import audit

from .selectors import get_visible_person


def _login_json(person):
    user = User.objects.filter(person_id=person.id).first()
    return {"user": str(user.id) if user else None, "username": user.username if user else None}


class PersonLogin(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "access.manage", "PUT": "access.manage"}

    def get(self, request, person_id):
        return Response(_login_json(get_visible_person(request.user, person_id)))

    @transaction.atomic
    def put(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        wanted = request.data.get("user")
        user = None
        if wanted:
            try:
                wanted = serializers.UUIDField().run_validation(wanted)
            except serializers.ValidationError:
                raise serializers.ValidationError({"user": "Choose a login."}) from None
            user = User.objects.filter(pk=wanted).first()
            if user is None:
                raise serializers.ValidationError({"user": "That login does not exist."})
            if user.person_id and user.person_id != person.id:
                raise serializers.ValidationError({"user": "That login already belongs to another employee."})
        User.objects.filter(person_id=person.id).update(person_id=None)
        if user:
            user.person_id = person.id
            user.save(update_fields=["person_id", "updated_at"])
        audit.record(
            actor=request.user, action="people.person.link_login", object_type="people.person", object_id=person.id,
            changes={"employee_code": person.employee_code, "linked": bool(user)},
        )  # fmt: skip
        return Response(_login_json(person))
