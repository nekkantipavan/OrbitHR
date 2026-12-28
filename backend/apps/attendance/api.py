from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import in_plants, require_company_wide, require_plant
from apps.accounts.services import plant_scope
from apps.core import audit
from apps.leave.models import LeaveType
from apps.org.models import Plant
from apps.people.models import Person
from apps.people.selectors import get_visible_person, visible_people
from apps.rostering import services as roster

from . import compliance, compoff, services
from .models import AttendanceDay, Badge, Device, Punch, Regularisation
from .serializers import (
    BadgeSerializer,
    DeviceSerializer,
    PolicySerializer,
    RegularisationCreateSerializer,
    regularisation_json,
)

STATUSES = ["present", "half_day", "absent", "off", "missing_punch", "leave", "holiday"]
MAX_DAYS = 93


def _person_json(person):
    return {"id": str(person.id), "employee_code": person.employee_code, "name": person.full_name}


def _day_json(row: AttendanceDay) -> dict:
    return {
        "date": row.date,
        "status": row.status,
        "shift": {"id": str(row.shift_id), "code": row.shift.code, "colour": row.shift.colour}
        if row.shift_id
        else None,
        "first_in": row.first_in,
        "last_out": row.last_out,
        "punch_count": row.punch_count,
        "worked_minutes": row.worked_minutes,
        "late_minutes": row.late_minutes,
        "early_out_minutes": row.early_out_minutes,
        "overtime_minutes": row.overtime_minutes,
        "regularised": row.regularised,
    }


def _plant(user, plant_id):
    require_plant(user, plant_id)
    return get_object_or_404(Plant, pk=plant_id)


def _plant_and_day(user, params):
    try:
        plant_id = serializers.UUIDField().run_validation(params.get("plant"))
        day = serializers.DateField().run_validation(params.get("date"))
    except serializers.ValidationError:
        return None, None
    return _plant(user, plant_id), day


def _range(params):
    try:
        start = serializers.DateField().run_validation(params.get("from"))
        end = serializers.DateField().run_validation(params.get("to"))
    except serializers.ValidationError:
        return None
    if end < start or (end - start).days >= MAX_DAYS:
        return None
    return start, end


BAD_PLANT_DATE = {"detail": "Give a plant and a date as YYYY-MM-DD."}
BAD_RANGE = {"detail": f"Give from and to as YYYY-MM-DD, with to not before from and at most {MAX_DAYS} days."}


class DailyView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        plant, day = _plant_and_day(request.user, request.query_params)
        if plant is None:
            return Response(BAD_PLANT_DATE, status=400)
        jobs = roster.jobs_between(day, day, plant_id=plant.id).exclude(person__status="exited")
        people = {j.person_id: j for j in jobs if roster.job_on([j], day)}
        stored = {
            r.person_id: r for r in AttendanceDay.objects.filter(date=day, person_id__in=people).select_related("shift")
        }
        summary = {name: 0 for name in [*STATUSES, "not_processed"]}
        rows = []
        for job in sorted(people.values(), key=lambda j: j.person.employee_code):
            row = stored.get(job.person_id)
            state = row.status if row else "not_processed"
            summary[state] += 1
            rows.append(
                {"person": _person_json(job.person), "designation": job.designation.name, "status": state}
                | (_day_json(row) | {"status": state} if row else {})
            )
        return Response(
            {"plant": {"id": str(plant.id), "name": plant.name}, "date": day, "summary": summary, "rows": rows}
        )


class ProcessView(APIView):
    """Works out (or re-works out) a day for a plant, e.g. after a late device upload or a roster change."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "attendance.manage"}

    def post(self, request):
        plant, day = _plant_and_day(request.user, request.data)
        if plant is None:
            return Response(BAD_PLANT_DATE, status=400)
        count = services.process_date(day, plant.id)
        audit.record(
            actor=request.user,
            action="attendance.process",
            object_type="org.plant",
            object_id=plant.id,
            changes={"date": day.isoformat(), "people": count},
        )
        return Response({"date": day, "people": count})


class PersonAttendanceView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        window = _range(request.query_params)
        if window is None:
            return Response(BAD_RANGE, status=400)
        rows = AttendanceDay.objects.filter(person=person, date__range=window).select_related("shift").order_by("date")
        return Response({"person": _person_json(person), "days": [_day_json(r) for r in rows]})


class EnrolmentView(APIView):
    """Who at a plant has a card, fingerprint or QR id on file, and who has none."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            return Response({"detail": "Give a plant."}, status=400)
        plant = _plant(request.user, plant_id)
        today = timezone.localdate()
        people = {
            j.person_id: j.person for j in roster.jobs_between(today, today, plant_id=plant.id).select_related("person")
        }
        ids: dict = {}
        for b in Badge.objects.filter(person_id__in=people, is_active=True).order_by("badge_id"):
            ids.setdefault(b.person_id, []).append(b.badge_id)
        rows = [
            {"person": _person_json(p), "badge_ids": ids.get(p.id, [])}
            for p in sorted(people.values(), key=lambda p: p.employee_code)
        ]
        enrolled = sum(1 for r in rows if r["badge_ids"])
        totals = {"staff": len(rows), "enrolled": enrolled, "not_enrolled": len(rows) - enrolled}
        return Response({"plant": {"id": str(plant.id), "name": plant.name}, "rows": rows, "totals": totals})


class ReportView(APIView):
    """Per-person totals for a plant over a date range: what the Reports tab shows."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        window = _range(request.query_params)
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            plant_id = None
        if window is None or plant_id is None:
            return Response(BAD_RANGE, status=400)
        plant = _plant(request.user, plant_id)
        people = {
            j.person_id: j.person for j in roster.jobs_between(*window, plant_id=plant.id).select_related("person")
        }
        counts: dict = {}
        for r in (
            AttendanceDay.objects.filter(date__range=window, person_id__in=people)
            .values("person_id", "status")
            .annotate(n=Count("id"))
        ):
            counts.setdefault(r["person_id"], {})[r["status"]] = r["n"]
        lates = {
            r["person_id"]: r
            for r in AttendanceDay.objects.filter(date__range=window, person_id__in=people)
            .values("person_id")
            .annotate(minutes=Sum("late_minutes"), days=Count("id", filter=Q(late_minutes__gt=0)))
        }
        totals = {name: 0 for name in STATUSES} | {"staff": len(people), "marked": 0, "late_days": 0, "late_minutes": 0}
        rows = []
        for person in sorted(people.values(), key=lambda p: p.employee_code):
            mine = counts.get(person.id, {})
            late = lates.get(person.id, {"minutes": 0, "days": 0})
            row = {name: mine.get(name, 0) for name in STATUSES}
            row |= {"marked": sum(mine.values()), "late_days": late["days"], "late_minutes": late["minutes"] or 0}
            for key in [*STATUSES, "marked", "late_days", "late_minutes"]:
                totals[key] += row[key]
            rows.append({"person": _person_json(person)} | row)
        return Response(
            {
                "plant": {"id": str(plant.id), "name": plant.name},
                "from": window[0],
                "to": window[1],
                "days": (window[1] - window[0]).days + 1,
                "totals": totals,
                "rows": rows,
            }
        )


class OvertimeView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        window = _range(request.query_params)
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            plant_id = None
        if window is None or plant_id is None:
            return Response(BAD_RANGE, status=400)
        plant = _plant(request.user, plant_id)
        at_plant = roster.jobs_between(*window, plant_id=plant.id).values_list("person_id", flat=True)
        totals = (
            AttendanceDay.objects.filter(date__range=window, person_id__in=at_plant, overtime_minutes__gt=0)
            .values("person_id")
            .annotate(minutes=Sum("overtime_minutes"), days=Count("id"))
        )
        by_person = {t["person_id"]: t for t in totals}
        rows = [
            {"person": _person_json(p), "overtime_minutes": by_person[p.id]["minutes"], "days": by_person[p.id]["days"]}
            for p in Person.objects.filter(id__in=by_person).order_by("employee_code")
        ]
        return Response(
            {"plant": {"id": str(plant.id), "name": plant.name}, "from": window[0], "to": window[1], "rows": rows}
        )


class UnmatchedPunchView(APIView):
    """Punches whose badge belongs to nobody yet: a new joiner without a badge on file, or a typo."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        punches = Punch.objects.filter(person__isnull=True).order_by("-punched_at")
        if plant_scope(request.user) is not None:
            punches = punches.filter(device_code__in=in_plants(Device.objects.all(), request.user).values("code"))
        punches = punches[:200]
        return Response(
            [
                {
                    "id": str(p.id),
                    "badge_id": p.badge_id,
                    "device_code": p.device_code,
                    "method": p.method,
                    "punched_at": p.punched_at,
                }
                for p in punches
            ]
        )


class RegularisationListCreate(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view", "POST": "attendance.regularise"}

    def get(self, request):
        rows = Regularisation.objects.select_related("person").order_by("-date", "-created_at")
        if plant_scope(request.user) is not None:
            rows = rows.filter(person_id__in=visible_people(request.user).values("pk"))
        wanted = request.query_params.get("status")
        if wanted in {"pending", "approved", "rejected"}:
            rows = rows.filter(status=wanted)
        return Response([regularisation_json(r) for r in rows[:200]])

    @transaction.atomic
    def post(self, request):
        data = RegularisationCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        get_visible_person(request.user, data.validated_data["person"].id)
        reg = Regularisation.objects.create(**data.validated_data, requested_by_id=request.user.id)
        audit.record(
            actor=request.user,
            action="attendance.regularisation.request",
            object_type="attendance.regularisation",
            object_id=reg.id,
            changes={"date": reg.date.isoformat()},
        )
        return Response(regularisation_json(reg), status=status.HTTP_201_CREATED)


class BulkInput(serializers.Serializer):
    date = serializers.DateField()
    people = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=300)
    in_time = serializers.TimeField(input_formats=["%H:%M"])
    out_time = serializers.TimeField(input_formats=["%H:%M"])
    reason = serializers.CharField(max_length=300)


class RegularisationBulk(APIView):
    """One start and end time for many people on one day. It only raises requests: someone else approves each."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "attendance.regularise"}

    @transaction.atomic
    def post(self, request):
        data = BulkInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        zone = timezone.get_current_timezone()
        start = datetime.combine(v["date"], v["in_time"], tzinfo=zone)
        end = datetime.combine(v["date"], v["out_time"], tzinfo=zone)
        if end <= start:
            end += timedelta(days=1)  # an overnight shift ends the next morning
        visible = {p.id: p for p in visible_people(request.user).filter(pk__in=v["people"])}
        waiting = set(
            Regularisation.objects.filter(
                person_id__in=visible, date=v["date"], status=Regularisation.Status.PENDING
            ).values_list("person_id", flat=True)
        )
        created, skipped = 0, []
        for person_id in dict.fromkeys(v["people"]):
            person = visible.get(person_id)
            if person is None:
                skipped.append({"person": str(person_id), "reason": "Not found."})
            elif person_id in waiting:
                skipped.append({"person": str(person_id), "reason": "Already waiting for a decision."})
            else:
                Regularisation.objects.create(
                    person=person, date=v["date"], requested_in=start, requested_out=end,
                    reason=v["reason"], requested_by_id=request.user.id,
                )  # fmt: skip
                created += 1
        if created:
            audit.record(
                actor=request.user, action="attendance.regularisation.bulk", object_type="attendance.regularisation",
                object_id=None, changes={"date": v["date"].isoformat(), "created": created, "skipped": len(skipped)},
            )  # fmt: skip
        return Response({"created": created, "skipped": skipped}, status=status.HTTP_201_CREATED)


class RegularisationDecide(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "attendance.approve"}

    @transaction.atomic
    def post(self, request, pk):
        reg = get_object_or_404(Regularisation.objects.select_for_update().select_related("person"), pk=pk)
        get_visible_person(request.user, reg.person_id)
        decision = request.data.get("decision")
        if decision not in ("approve", "reject"):
            raise serializers.ValidationError({"decision": "Choose approve or reject."})
        if reg.status != Regularisation.Status.PENDING:
            raise serializers.ValidationError({"detail": "This request has already been decided."})
        if reg.requested_by_id == request.user.id:
            raise PermissionDenied("Someone else has to decide a request you raised.")
        reg.status = Regularisation.Status.APPROVED if decision == "approve" else Regularisation.Status.REJECTED
        reg.decided_by_id = request.user.id
        reg.decided_at = timezone.now()
        reg.decision_note = str(request.data.get("note", ""))[:300]
        reg.save()
        if decision == "approve":
            services.compute_day(reg.person, reg.date)
        audit.record(
            actor=request.user,
            action=f"attendance.regularisation.{decision}",
            object_type="attendance.regularisation",
            object_id=reg.id,
            changes={"date": reg.date.isoformat()},
        )
        return Response(regularisation_json(reg))


class DeviceViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = DeviceSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {"list": "attendance.view", "create": "attendance.manage", "partial_update": "attendance.manage"}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return in_plants(Device.objects.select_related("plant"), self.request.user).order_by("code")

    @transaction.atomic
    def perform_create(self, serializer):
        require_plant(self.request.user, serializer.validated_data["plant"].id)
        device = serializer.save()
        audit.record(
            actor=self.request.user,
            action="attendance.device.create",
            object_type="attendance.device",
            object_id=device.id,
            changes={"code": device.code},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        old = serializer.instance
        if "plant" in serializer.validated_data:
            require_plant(self.request.user, serializer.validated_data["plant"].id)
        changed = sorted(f for f, v in serializer.validated_data.items() if getattr(old, f) != v)
        device = serializer.save()
        if changed:
            audit.record(
                actor=self.request.user,
                action="attendance.device.update",
                object_type="attendance.device",
                object_id=device.id,
                changes={"code": device.code, "fields": changed},
            )


class PlantGeofence(APIView):
    """Whether staff may punch from a phone at a plant, and the circle they must be inside. Off unless switched on."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"PUT": "attendance.manage"}

    @transaction.atomic
    def put(self, request, pk):
        require_plant(request.user, pk)
        plant = get_object_or_404(Plant, pk=pk)
        enabled = request.data.get("enabled")
        if not isinstance(enabled, bool):
            return Response({"detail": "Say whether phone check-in is on or off."}, status=400)
        if enabled:
            try:
                lat = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
                lng = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
                size = serializers.IntegerField(min_value=20, max_value=2000)
                plant.latitude = lat.run_validation(request.data.get("latitude"))
                plant.longitude = lng.run_validation(request.data.get("longitude"))
                plant.geofence_m = size.run_validation(request.data.get("geofence_m"))
            except serializers.ValidationError:
                return Response(
                    {"detail": "Give latitude (-90 to 90), longitude (-180 to 180) and a radius of 20 to 2000 metres."},
                    status=400,
                )
        plant.mobile_checkin = enabled
        plant.save(update_fields=["latitude", "longitude", "geofence_m", "mobile_checkin", "updated_at"])
        audit.record(
            actor=request.user,
            action="attendance.geofence.set",
            object_type="org.plant",
            object_id=plant.id,
            changes={"enabled": enabled, "geofence_m": plant.geofence_m},
        )
        return Response(
            {
                "id": str(plant.id),
                "latitude": plant.latitude,
                "longitude": plant.longitude,
                "geofence_m": plant.geofence_m,
                "mobile_checkin": plant.mobile_checkin,
            }
        )


class MyCheckIn(APIView):
    """Punch from the employee's own phone, only from inside the circle of the plant they work at."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Whether the Check in button should be shown to this login at all."""
        if not request.user.person_id:
            return Response({"enabled": False})
        person = get_object_or_404(Person, pk=request.user.person_id)
        return Response({"enabled": services.mobile_enabled(person)})

    def post(self, request):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        try:
            lat = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90).run_validation(
                request.data.get("latitude")
            )
            lng = serializers.DecimalField(
                max_digits=9, decimal_places=6, min_value=-180, max_value=180
            ).run_validation(request.data.get("longitude"))
        except serializers.ValidationError:
            return Response({"detail": "Your phone did not share its location."}, status=400)
        person = get_object_or_404(Person, pk=request.user.person_id)
        result = services.mobile_punch(person, float(lat), float(lng))
        if result["error"]:
            return Response({"detail": result["error"]}, status=result["status"])
        return Response({"punched_at": result["punch"].punched_at}, status=201)


class PolicyView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view", "PATCH": "attendance.manage"}

    def get(self, request):
        return Response(PolicySerializer(services.get_policy()).data)

    @transaction.atomic
    def patch(self, request):
        require_company_wide(request.user)
        policy = services.get_policy()
        data = PolicySerializer(policy, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changed = sorted(f for f, v in data.validated_data.items() if getattr(policy, f) != v)
        data.save()
        if changed:
            audit.record(
                actor=request.user,
                action="attendance.policy.update",
                object_type="attendance.policy",
                object_id=policy.id,
                changes={"fields": changed},
            )
        return Response(data.data)


class BadgeList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view", "POST": "attendance.manage"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        return Response(
            BadgeSerializer(Badge.objects.filter(person=person).order_by("-is_active", "badge_id"), many=True).data
        )

    @transaction.atomic
    def post(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        data = BadgeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        badge = data.save(person=person)
        services.link_badge_punches(badge)
        audit.record(
            actor=request.user,
            action="attendance.badge.add",
            object_type="people.person",
            object_id=person.id,
            changes={"badge_id": badge.badge_id},
        )
        return Response(BadgeSerializer(badge).data, status=status.HTTP_201_CREATED)


class BadgeDeactivate(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "attendance.manage"}

    @transaction.atomic
    def post(self, request, pk):
        badge = get_object_or_404(Badge, pk=pk)
        get_visible_person(request.user, badge.person_id)
        if badge.is_active:
            badge.is_active = False
            badge.save(update_fields=["is_active", "updated_at"])
            audit.record(
                actor=request.user,
                action="attendance.badge.stop",
                object_type="people.person",
                object_id=badge.person_id,
                changes={"badge_id": badge.badge_id},
            )
        return Response(BadgeSerializer(badge).data)


class ComplianceView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        window = _range(request.query_params)
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            plant_id = None
        if window is None or plant_id is None:
            return Response(BAD_RANGE, status=400)
        plant = _plant(request.user, plant_id)
        rows = compliance.findings(plant, *window)
        return Response({"findings": [r | {"person": _person_json(r["person"])} for r in rows]})


class RosterRestView(APIView):
    """Warnings for a roster week: someone's planned rest between two shifts is shorter than the policy asks."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
            week = serializers.DateField().run_validation(request.query_params.get("week"))
        except serializers.ValidationError:
            return Response({"detail": "Give a plant and a week as YYYY-MM-DD."}, status=400)
        plant = _plant(request.user, plant_id)
        required = services.get_policy().rest_hours
        found = compliance.planned_rest_warnings(plant, roster.monday(week), required)
        return Response(
            {
                "required": required,
                "warnings": [w | {"person": _person_json(w["person"]), "required": required} for w in found],
            }
        )


class MusterView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view"}

    def get(self, request):
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
            month = serializers.DateField().run_validation(f"{request.query_params.get('month')}-01")
        except serializers.ValidationError:
            return Response({"detail": "Give a plant and a month as YYYY-MM."}, status=400)
        plant = _plant(request.user, plant_id)
        days, rows = compliance.muster(plant, month)
        return Response({"days": days, "rows": [r | {"person": _person_json(r["person"])} for r in rows]})


class CompOffView(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "attendance.view", "POST": "leave.approve"}

    def get(self, request):
        window = _range(request.query_params)
        try:
            plant_id = serializers.UUIDField().run_validation(request.query_params.get("plant"))
        except serializers.ValidationError:
            plant_id = None
        if window is None or plant_id is None:
            return Response(BAD_RANGE, status=400)
        rows = compoff.candidates(_plant(request.user, plant_id), *window)
        return Response([r | {"person": _person_json(r["person"]), "days": f"{r['days']:.1f}"} for r in rows])

    def post(self, request):
        try:
            person_id = serializers.UUIDField().run_validation(request.data.get("person"))
            type_id = serializers.UUIDField().run_validation(request.data.get("leave_type"))
            day = serializers.DateField().run_validation(request.data.get("date"))
        except serializers.ValidationError:
            return Response({"detail": "Give a person, a date and a leave type."}, status=400)
        person = get_visible_person(request.user, person_id)
        if request.user.person_id == person.id:
            raise PermissionDenied("Someone else has to give you comp-off.")
        leave_type = get_object_or_404(LeaveType, pk=type_id, is_active=True)
        try:
            made = compoff.grant(person, day, leave_type, request.user.id)
        except compoff.CompOffError as exc:
            return Response({"detail": str(exc)}, status=400)
        audit.record(
            actor=request.user, action="leave.comp_off.grant", object_type="leave.compoff", object_id=made.id,
            changes={"date": str(day), "days": str(made.days)},
        )  # fmt: skip
        return Response({"id": str(made.id)}, status=201)
