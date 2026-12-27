from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import require_plant
from apps.accounts.services import plant_scope
from apps.core import audit
from apps.org.models import OrgUnit, Plant

from . import selectors, services
from .models import Employment, Person
from .serializers import ChangeEmploymentSerializer, PersonSerializer


class ListFilters(serializers.Serializer):
    plant = serializers.UUIDField(required=False)
    department = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Person.Status.choices, required=False)
    probation = serializers.BooleanField(required=False, default=False)


class ExitInput(serializers.Serializer):
    last_working_day = serializers.DateField()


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
        "exit": "people.manage",
    }

    def get_queryset(self):
        people = selectors.people_with_current_job(self.request.query_params.get("search", ""))
        if self.action == "list":
            people = self._filtered(people)
        return selectors.visible_people(self.request.user, people)

    def _filtered(self, people):
        data = ListFilters(data=self.request.query_params.dict())
        data.is_valid(raise_exception=True)
        v = data.validated_data
        open_job = {"employments__valid_to__isnull": True}
        if v.get("plant"):
            open_job["employments__plant_id"] = v["plant"]
        if v.get("department"):
            open_job["employments__org_unit_id"] = v["department"]
        if v.get("plant") or v.get("department"):
            people = people.filter(**open_job)
        if v.get("status"):
            people = people.filter(status=v["status"])
        if v.get("probation"):
            people = people.filter(probation_ends__gte=timezone.localdate())
        return people

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        person = self.perform_create(serializer)
        shown = selectors.people_with_current_job().get(pk=person.pk)
        return Response(PersonSerializer(shown).data, status=status.HTTP_201_CREATED)

    def _first_job(self, serializer) -> dict | None:
        """The job a new person starts in. A login limited to some plants must give one, in its own plants,
        or nobody it can see would find the person."""
        limited = plant_scope(self.request.user) is not None
        raw = self.request.data.get("job")
        if raw is None:
            if limited:
                raise ValidationError({"job": "Say which plant and designation this person starts in."})
            return None
        if not isinstance(raw, dict):
            raise ValidationError({"job": "Send the job as an object."})
        start = raw.get("effective_from") or serializer.validated_data.get("joined_on") or timezone.localdate()
        data = ChangeEmploymentSerializer(data={**raw, "effective_from": str(start)})
        data.is_valid(raise_exception=True)
        fields = dict(data.validated_data)
        require_plant(self.request.user, fields["plant"].id)
        return fields

    def perform_create(self, serializer):
        job = self._first_job(serializer)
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
                if job:
                    effective_from = job.pop("effective_from")
                    services.change_employment(person, effective_from=effective_from, **job)
                    audit.record(
                        actor=self.request.user,
                        action="people.employment.change",
                        object_type="people.person",
                        object_id=person.id,
                        changes={"effective_from": effective_from.isoformat(), "plant": str(job["plant"].pk)},
                    )
        except IntegrityError as error:
            raise ValidationError({"employee_code": "This employee code is already in use."}) from error
        return person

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

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def exit(self, request, pk=None):
        person = self.get_object()
        data = ExitInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.end_employment(
                person, last_working_day=data.validated_data["last_working_day"], today=timezone.localdate()
            )
        except services.EmploymentError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        audit.record(
            actor=request.user,
            action="people.employment.end",
            object_type="people.person",
            object_id=person.id,
            changes={"last_working_day": person.exited_on.isoformat()},
        )
        return Response(PersonSerializer(selectors.people_with_current_job().get(pk=person.pk)).data)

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


class OrgChart(APIView):
    """Today's departments, sections and lines of one plant, with who works in each."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "people.view"}

    def get(self, request):
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            return Response({"detail": "Choose a plant."}, status=400)
        require_plant(request.user, plant_id)
        plant = get_object_or_404(Plant, pk=plant_id)
        today = timezone.localdate()
        jobs = (
            Employment.objects.filter(plant=plant, valid_from__lte=today)
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=today))
            .exclude(person__status="exited")
            .select_related("person", "designation")
            .order_by("person__employee_code")
        )
        people: dict = {}
        for job in jobs:
            people.setdefault(job.org_unit_id, []).append(
                {
                    "id": str(job.person_id),
                    "employee_code": job.person.employee_code,
                    "name": job.person.full_name,
                    "designation": job.designation.name,
                }
            )
        units = OrgUnit.objects.filter(Q(plant=plant) | Q(plant__isnull=True)).order_by("name")
        shown = [
            {
                "id": str(u.id),
                "name": u.name,
                "kind": u.kind,
                "parent": str(u.parent_id) if u.parent_id else None,
                "people": people.get(u.id, []),
            }
            for u in units
        ]
        return Response(
            {"total": sum(len(x) for x in people.values()), "units": shown, "unassigned": people.get(None, [])}
        )
