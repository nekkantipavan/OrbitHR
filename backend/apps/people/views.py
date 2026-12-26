from django.db import IntegrityError, transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import PermissionByAction
from apps.accounts.scope import require_company_wide, require_plant
from apps.core import audit

from . import selectors, services
from .serializers import ChangeEmploymentSerializer, PersonSerializer


class PersonViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = PersonSerializer
    permission_classes = [PermissionByAction]
    permission_map = {
        "list": "people.view",
        "retrieve": "people.view",
        "create": "people.manage",
        "partial_update": "people.manage",  # a full PUT is deliberately not listed, so it is refused
        "change_employment": "people.manage",
    }

    def get_queryset(self):
        people = selectors.people_with_current_job(self.request.query_params.get("search", ""))
        return selectors.visible_people(self.request.user, people)

    def perform_create(self, serializer):
        require_company_wide(self.request.user)  # a new person has no plant yet
        # The serializer already rejects a used code; this covers two people saving the same code at once.
        try:
            with transaction.atomic():
                person = serializer.save()
                audit.record(
                    actor=self.request.user,
                    action="people.person.create",
                    object_type="people.person",
                    object_id=person.id,
                    changes={"employee_code": person.employee_code, "name": person.full_name},
                )
        except IntegrityError as error:
            raise ValidationError({"employee_code": "This employee code is already in use."}) from error

    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                # Names of the fields that really changed. Values are not logged: date of birth is personal.
                changed = sorted(
                    f for f, v in serializer.validated_data.items() if getattr(serializer.instance, f) != v
                )
                person = serializer.save()
                if changed:
                    audit.record(
                        actor=self.request.user,
                        action="people.person.update",
                        object_type="people.person",
                        object_id=person.id,
                        changes={"fields": changed},
                    )
        except IntegrityError as error:
            raise ValidationError({"employee_code": "This employee code is already in use."}) from error

    @action(detail=True, methods=["post"], url_path="employment")
    def change_employment(self, request, pk=None):
        person = self.get_object()
        data = ChangeEmploymentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        fields = dict(data.validated_data)
        effective_from = fields.pop("effective_from")
        require_plant(request.user, fields["plant"].id)
        try:
            services.change_employment(person, effective_from=effective_from, **fields)
            audit.record(
                actor=request.user,
                action="people.employment.change",
                object_type="people.person",
                object_id=person.id,
                changes={"effective_from": effective_from.isoformat()}
                | {key: str(getattr(value, "pk", value)) for key, value in fields.items() if value not in (None, "")},
            )
        except services.EmploymentError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            PersonSerializer(selectors.people_with_current_job().get(pk=person.pk)).data, status=status.HTTP_201_CREATED
        )
