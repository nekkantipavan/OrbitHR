from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import require_company_wide, require_plant
from apps.accounts.services import plant_scope
from apps.core import audit
from apps.people.models import Person
from apps.people.selectors import get_visible_person, visible_people

from . import pdf, services
from .models import Holiday, LeaveRequest, LeaveType
from .serializers import (
    HolidaySerializer,
    LeaveRequestCreateSerializer,
    LeaveTypeSerializer,
    leave_request_json,
    one,
)


class RuleBroken(APIException):
    status_code = 400
    default_detail = "This breaks a leave rule."


def _rules(call, *args, **kwargs):
    """Runs a leave service call and turns its rule errors into plain 400 (or 403) answers."""
    try:
        return call(*args, **kwargs)
    except services.LeaveForbidden as exc:
        raise PermissionDenied(str(exc)) from exc
    except services.LeaveRuleError as exc:
        raise RuleBroken(str(exc)) from exc


def _audit(request, action, object_type, obj_id, changes):
    audit.record(actor=request.user, action=action, object_type=object_type, object_id=obj_id, changes=changes)


class LeaveTypeViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    serializer_class = LeaveTypeSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {"list": "leave.view", "create": "leave.manage", "partial_update": "leave.manage"}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return LeaveType.objects.order_by("code")

    @transaction.atomic
    def perform_create(self, serializer):
        require_company_wide(self.request.user)
        obj = serializer.save()
        _audit(self.request, "leave.type.create", "leave.leavetype", obj.id, {"code": obj.code})

    @transaction.atomic
    def perform_update(self, serializer):
        require_company_wide(self.request.user)
        old = serializer.instance
        changed = sorted(f for f, v in serializer.validated_data.items() if getattr(old, f) != v)
        obj = serializer.save()
        if changed:
            _audit(self.request, "leave.type.update", "leave.leavetype", obj.id, {"code": obj.code, "fields": changed})


class HolidayViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = HolidaySerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {"list": "leave.view", "create": "leave.manage", "destroy": "leave.manage"}

    def get_queryset(self):
        rows = Holiday.objects.select_related("plant").order_by("date", F("plant__name").asc(nulls_first=True))
        scope = plant_scope(self.request.user)
        return rows if scope is None else rows.filter(Q(plant__isnull=True) | Q(plant_id__in=scope))

    def _may_change(self, plant_id):
        if plant_id is None:
            require_company_wide(self.request.user)
        else:
            require_plant(self.request.user, plant_id)

    def list(self, request, *args, **kwargs):
        raw = request.query_params.get("year")
        try:
            year = int(raw) if raw else timezone.localdate().year
        except ValueError:
            return Response({"detail": "Give the year as a number."}, status=400)
        rows = self.get_queryset().filter(date__year=year)
        return Response(self.get_serializer(rows, many=True).data)

    @transaction.atomic
    def perform_create(self, serializer):
        plant = serializer.validated_data.get("plant")
        self._may_change(plant.id if plant else None)
        obj = serializer.save()
        _audit(self.request, "leave.holiday.create", "leave.holiday", obj.id, {"date": obj.date.isoformat()})
        services.announce_holiday(obj.plant_id, obj.date)

    @transaction.atomic
    def perform_destroy(self, instance):
        self._may_change(instance.plant_id)
        _audit(self.request, "leave.holiday.delete", "leave.holiday", instance.id, {"date": instance.date.isoformat()})
        plant_id, day = instance.plant_id, instance.date
        instance.delete()
        services.announce_holiday(plant_id, day)


class RequestList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "leave.view", "POST": "leave.request"}

    def get(self, request):
        rows = LeaveRequest.objects.select_related("person", "leave_type").order_by("-start_date", "-created_at")
        if plant_scope(request.user) is not None:
            rows = rows.filter(person_id__in=visible_people(request.user).values("pk"))
        wanted = request.query_params.get("status")
        if wanted in {s.value for s in LeaveRequest.Status}:
            rows = rows.filter(status=wanted)
        person = request.query_params.get("person")
        if person:
            try:
                rows = rows.filter(person_id=serializers.UUIDField().run_validation(person))
            except serializers.ValidationError:
                return Response({"detail": "Give the person as an id."}, status=400)
        return Response([leave_request_json(r) for r in rows[:200]])

    @transaction.atomic
    def post(self, request):
        data = LeaveRequestCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        get_visible_person(request.user, v["person"].id)
        req = _rules(
            services.request_leave,
            person=v["person"],
            leave_type=v["leave_type"],
            start=v["start_date"],
            end=v["end_date"],
            half_day=v["half_day"],
            reason=v["reason"],
            requested_by=request.user.id,
        )
        _audit(request, "leave.request.create", "leave.leaverequest", req.id, {"start": req.start_date.isoformat()})
        return Response(leave_request_json(req), status=status.HTTP_201_CREATED)


class RequestDecide(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "leave.approve"}

    @transaction.atomic
    def post(self, request, pk):
        req = get_object_or_404(LeaveRequest.objects.select_for_update().select_related("person", "leave_type"), pk=pk)
        get_visible_person(request.user, req.person_id)
        decision = request.data.get("decision")
        if decision not in ("approve", "reject"):
            raise serializers.ValidationError({"decision": "Choose approve or reject."})
        _rules(
            services.decide,
            req,
            decided_by=request.user.id,
            approve=decision == "approve",
            note=str(request.data.get("note", "")),
        )
        _audit(
            request, f"leave.request.{decision}", "leave.leaverequest", req.id, {"start": req.start_date.isoformat()}
        )
        return Response(leave_request_json(req))


class RequestPdf(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "leave.view"}

    def get(self, request, pk):
        req = get_object_or_404(LeaveRequest.objects.select_related("person", "leave_type"), pk=pk)
        get_visible_person(request.user, req.person_id)
        response = HttpResponse(pdf.leave_slip_pdf(req), content_type="application/pdf")
        response["Content-Disposition"] = (
            f'attachment; filename="leave-{req.person.employee_code}-{req.start_date}.pdf"'
        )
        return response


class RequestCancel(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "leave.request"}

    @transaction.atomic
    def post(self, request, pk):
        req = get_object_or_404(LeaveRequest.objects.select_for_update().select_related("person", "leave_type"), pk=pk)
        get_visible_person(request.user, req.person_id)
        _rules(services.cancel, req)
        _audit(request, "leave.request.cancel", "leave.leaverequest", req.id, {"start": req.start_date.isoformat()})
        return Response(leave_request_json(req))


class Preview(APIView):
    """How many working days a range would use, before anyone sends the request."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "leave.view"}

    def get(self, request):
        try:
            person_id = serializers.UUIDField().run_validation(request.query_params.get("person"))
            start = serializers.DateField().run_validation(request.query_params.get("start"))
            end = serializers.DateField().run_validation(request.query_params.get("end"))
        except serializers.ValidationError:
            return Response({"detail": "Give person, start and end."}, status=400)
        if end < start or (end - start).days >= services.MAX_DAYS:
            return Response(
                {"detail": "Give a range of at most a year, with the end not before the start."}, status=400
            )
        person = get_visible_person(request.user, person_id)
        half = request.query_params.get("half_day") in ("1", "true")
        return Response({"days": one(services.count_days(person, start, end, half)), "year": start.year})


def balance_rows(person, year: int) -> list[dict]:
    rows = []
    for leave_type in LeaveType.objects.filter(is_active=True).order_by("code"):
        b = services.balance(person, leave_type, year)
        rows.append(
            {
                "leave_type": {"id": str(leave_type.id), "code": leave_type.code, "name": leave_type.name},
                "quota": one(b["quota"]),
                "used": one(b["used"]),
                "pending": one(b["pending"]),
                "remaining": one(b["remaining"]),
            }
        )
    return rows


class MyLeave(APIView):
    """An employee's own leave: balances and requests, and a way to ask for leave. It needs a login linked to an
    employee and no permission, because it only ever touches that one person; a second person still decides."""

    permission_classes = [IsAuthenticated]

    def _person(self, request):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        return get_object_or_404(Person, pk=request.user.person_id)

    def get(self, request):
        person = self._person(request)
        rows = LeaveRequest.objects.filter(person=person).select_related("person", "leave_type")
        return Response(
            {
                "balances": balance_rows(person, timezone.localdate().year),
                "requests": [leave_request_json(r) for r in rows.order_by("-start_date", "-created_at")[:100]],
                "types": [
                    {"id": str(t.id), "code": t.code, "name": t.name}
                    for t in LeaveType.objects.filter(is_active=True).order_by("code")
                ],
            }
        )

    @transaction.atomic
    def post(self, request):
        person = self._person(request)
        data = LeaveRequestCreateSerializer(data={**request.data, "person": str(person.id)})
        data.is_valid(raise_exception=True)
        v = data.validated_data
        req = _rules(
            services.request_leave,
            own=True,
            person=person,
            leave_type=v["leave_type"],
            start=v["start_date"],
            end=v["end_date"],
            half_day=v["half_day"],
            reason=v["reason"],
            requested_by=request.user.id,
        )
        _audit(request, "leave.request.create", "leave.leaverequest", req.id, {"start": req.start_date.isoformat()})
        return Response(leave_request_json(req), status=status.HTTP_201_CREATED)


class Balances(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "leave.view"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        try:
            raw = request.query_params.get("year")
            year = int(raw) if raw else timezone.localdate().year
        except ValueError:
            return Response({"detail": "Give the year as a number."}, status=400)
        rows = balance_rows(person, year)
        return Response(rows)


class Rollover(APIView):
    """The year-end run. It touches everyone, so only a login that covers the whole company may do it."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "leave.manage"}

    def post(self, request):
        require_company_wide(request.user)
        this_year = timezone.localdate().year
        field = serializers.IntegerField(min_value=this_year - 2, max_value=this_year)
        try:
            year = field.run_validation(request.data.get("year"))
        except serializers.ValidationError:
            return Response({"year": [f"Choose a year from {this_year - 2} to {this_year}."]}, status=400)
        credited = services.roll_over(year)
        audit.record(
            actor=request.user, action="leave.rollover", object_type="leave.leavetype", object_id=None,
            changes={"year": year, "credited": credited},
        )  # fmt: skip
        return Response({"year": year, "credited": credited})
