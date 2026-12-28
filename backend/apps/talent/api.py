"""Small record screens share one shape: list, add, change. Each says who may, and what a login may see."""

from io import BytesIO
from xml.sax.saxutils import escape

from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import require_company_wide, require_plant
from apps.accounts.services import plant_scope
from apps.core import audit
from apps.people.document_serializers import MAX_BYTES, detect
from apps.people.models import Employment
from apps.people.selectors import get_visible_person, visible_people

from .models import (
    AppraisalCycle,
    AppraisalReview,
    AppraisalSelfReview,
    Candidate,
    LetterTemplate,
    Opening,
    PoshComplaint,
    TrainingAttendance,
    TrainingSession,
)


def who(person) -> str:
    return f"{person.employee_code} {person.full_name}"


class RecordViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    pagination_class = None
    permission_classes = [PermissionByAction]
    http_method_names = ["get", "post", "patch", "head", "options"]
    area = ""  # permission prefix
    audit_name = ""

    @property
    def permission_map(self):
        view, manage = f"{self.area}.view", f"{self.area}.manage"
        return {"list": view, "create": manage, "partial_update": manage}

    def check_record(self, data, instance) -> None:
        """Refuse a record this login may not touch (404) or that breaks a rule (400)."""

    def extra(self) -> dict:
        return {}

    def _save(self, serializer, verb, **extra):
        self.check_record(serializer.validated_data, serializer.instance)
        record = serializer.save(**extra)
        # only which record changed: several of these hold private text
        audit.record(
            actor=self.request.user, action=f"{self.audit_name}.{verb}", object_type=self.audit_name,
            object_id=record.id, changes={"fields": sorted(serializer.validated_data)},
        )  # fmt: skip

    @transaction.atomic
    def perform_create(self, serializer):
        self._save(serializer, "create", **self.extra())

    @transaction.atomic
    def perform_update(self, serializer):
        self._save(serializer, "update")


def model_serializer(model_class, fields, read_only=(), **declared):
    meta = type("Meta", (), {"model": model_class, "fields": ["id", *fields], "read_only_fields": list(read_only)})
    return type(f"{model_class.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": meta, **declared})


def _value(data, instance, key):
    return data[key] if key in data else getattr(instance, key, None)


class OpeningViewSet(RecordViewSet):
    area, audit_name = "hiring", "talent.opening"
    serializer_class = model_serializer(Opening, ["plant", "title", "positions", "status"])

    def get_queryset(self):
        rows = Opening.objects.order_by("status", "-created_at")
        scope = plant_scope(self.request.user)
        return rows if scope is None else rows.filter(plant_id__in=scope)

    def check_record(self, data, instance):
        require_plant(self.request.user, _value(data, instance, "plant").id)


class CandidateViewSet(RecordViewSet):
    area, audit_name = "hiring", "talent.candidate"
    serializer_class = model_serializer(
        Candidate,
        ["opening", "name", "phone", "email", "stage", "note", "opening_title"],
        opening_title=serializers.CharField(source="opening.title", read_only=True),
    )

    def get_queryset(self):
        rows = Candidate.objects.select_related("opening").order_by("-created_at")
        scope = plant_scope(self.request.user)
        return rows if scope is None else rows.filter(opening__plant_id__in=scope)

    def check_record(self, data, instance):
        require_plant(self.request.user, _value(data, instance, "opening").plant_id)


class TrainingSessionViewSet(RecordViewSet):
    area, audit_name = "training", "talent.session"
    serializer_class = model_serializer(TrainingSession, ["plant", "title", "held_on", "hours", "trainer"])

    def get_queryset(self):
        rows = TrainingSession.objects.order_by("-held_on")
        scope = plant_scope(self.request.user)
        return rows if scope is None else rows.filter(plant_id__in=scope)

    def check_record(self, data, instance):
        plant = _value(data, instance, "plant")
        if plant is None:
            require_company_wide(self.request.user)
        else:
            require_plant(self.request.user, plant.id)


class PersonRecordViewSet(RecordViewSet):
    model = None

    def get_queryset(self):
        rows = self.model.objects.select_related("person").order_by("-created_at")
        return rows.filter(person_id__in=visible_people(self.request.user).values("pk"))

    def check_record(self, data, instance):
        get_visible_person(self.request.user, _value(data, instance, "person").id)


class TrainingAttendanceViewSet(PersonRecordViewSet):
    area, audit_name, model = "training", "talent.attendance", TrainingAttendance
    serializer_class = model_serializer(
        TrainingAttendance,
        ["session", "person", "completed", "who", "session_title", "has_certificate", "certificate_name"],
        who=serializers.SerializerMethodField(),
        get_who=lambda self, row: who(row.person),
        has_certificate=serializers.SerializerMethodField(),
        get_has_certificate=lambda self, row: bool(row.certificate),
        certificate_name=serializers.CharField(read_only=True),
        session_title=serializers.CharField(source="session.title", read_only=True),
    )


class TrainingCertificate(APIView):
    """One certificate (PDF, PNG or JPG, up to 5 MB) per attendance. Private: served only through this check."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "training.view", "POST": "training.manage"}

    def _row(self, request, pk):
        rows = TrainingAttendance.objects.filter(person_id__in=visible_people(request.user).values("pk"))
        return get_object_or_404(rows, pk=pk)

    def get(self, request, pk):
        row = self._row(request, pk)
        if not row.certificate:
            raise Http404
        response = FileResponse(
            row.certificate.open("rb"),
            as_attachment=True,
            filename=row.certificate_name,
            content_type=row.certificate_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    @transaction.atomic
    def post(self, request, pk):
        row = self._row(request, pk)
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Choose a file."})
        if upload.size > MAX_BYTES:
            raise serializers.ValidationError({"file": "The file is larger than 5 MB."})
        content_type = detect(upload)
        old_name = row.certificate.name
        row.certificate.save(upload.name, upload, save=False)
        row.certificate_name, row.certificate_type = upload.name[:255], content_type
        row.save()
        if old_name and old_name != row.certificate.name:
            row.certificate.storage.delete(old_name)
        audit.record(
            actor=request.user, action="talent.attendance.certificate", object_type="talent.attendance",
            object_id=row.id, changes={"person": row.person.employee_code},
        )  # fmt: skip
        return Response({"id": str(row.id), "has_certificate": True, "certificate_name": row.certificate_name})


class AppraisalCycleViewSet(RecordViewSet):
    area, audit_name = "appraisal", "talent.cycle"
    serializer_class = model_serializer(AppraisalCycle, ["name", "starts_on", "ends_on"])

    def get_queryset(self):
        return AppraisalCycle.objects.order_by("-starts_on")

    def check_record(self, data, instance):
        require_company_wide(self.request.user)
        if _value(data, instance, "ends_on") < _value(data, instance, "starts_on"):
            raise serializers.ValidationError({"ends_on": "A cycle cannot end before it starts."})


def _self_review(row):
    return AppraisalSelfReview.objects.filter(cycle_id=row.cycle_id, person_id=row.person_id).first()


class MyAppraisals(APIView):
    """The signed-in employee's own appraisal cycles: their self-review and, once final, the manager's rating."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        person_id, today = request.user.person_id, timezone.localdate()
        mine = {r.cycle_id: r for r in AppraisalSelfReview.objects.filter(person_id=person_id)}
        final = {
            r.cycle_id: r
            for r in AppraisalReview.objects.filter(person_id=person_id, status=AppraisalReview.Status.FINAL)
        }
        rows = []
        for c in AppraisalCycle.objects.order_by("-starts_on"):
            s, f = mine.get(c.id), final.get(c.id)
            rows.append(
                {
                    "cycle": str(c.id),
                    "name": c.name,
                    "starts_on": c.starts_on,
                    "ends_on": c.ends_on,
                    "open": c.starts_on <= today <= c.ends_on and f is None,
                    "self_rating": s.rating if s else None,
                    "self_comments": s.comments if s else "",
                    "final_rating": f.rating if f else None,
                    "final_comments": f.comments if f else "",
                }
            )
        return Response(rows)

    @transaction.atomic
    def put(self, request, cycle_id):
        if not request.user.person_id:
            raise NotFound("This login is not linked to an employee.")
        cycle = get_object_or_404(AppraisalCycle, pk=cycle_id)
        try:
            rating = serializers.IntegerField(min_value=1, max_value=5).run_validation(request.data.get("rating"))
            comments = serializers.CharField(max_length=2000, allow_blank=True).run_validation(
                request.data.get("comments") or ""
            )
        except serializers.ValidationError:
            return Response({"detail": "Give a rating from 1 to 5 and comments up to 2000 characters."}, status=400)
        person_id, today = request.user.person_id, timezone.localdate()
        decided = AppraisalReview.objects.filter(
            cycle=cycle, person_id=person_id, status=AppraisalReview.Status.FINAL
        ).exists()
        if decided or not cycle.starts_on <= today <= cycle.ends_on:
            return Response({"detail": "This review is closed, so it can no longer be changed."}, status=409)
        AppraisalSelfReview.objects.update_or_create(
            cycle=cycle, person_id=person_id, defaults={"rating": rating, "comments": comments}
        )
        audit.record(
            actor=request.user,
            action="talent.self_review.save",
            object_type="talent.cycle",
            object_id=cycle.id,
            changes={"rating": rating},
        )
        return Response({"cycle": str(cycle.id), "self_rating": rating, "self_comments": comments})


class AppraisalReviewViewSet(PersonRecordViewSet):
    area, audit_name, model = "appraisal", "talent.review", AppraisalReview
    serializer_class = model_serializer(
        AppraisalReview,
        ["cycle", "person", "rating", "comments", "status", "who", "cycle_name", "self_rating", "self_comments"],
        rating=serializers.IntegerField(min_value=1, max_value=5),
        who=serializers.SerializerMethodField(),
        get_who=lambda self, row: who(row.person),
        cycle_name=serializers.CharField(source="cycle.name", read_only=True),
        self_rating=serializers.SerializerMethodField(),
        get_self_rating=lambda self, row: _self_review(row).rating if _self_review(row) else None,
        self_comments=serializers.SerializerMethodField(),
        get_self_comments=lambda self, row: _self_review(row).comments if _self_review(row) else "",
    )

    def extra(self):
        return {"reviewer_id": self.request.user.id}

    def check_record(self, data, instance):
        super().check_record(data, instance)
        if instance is not None and instance.status == AppraisalReview.Status.FINAL:
            raise serializers.ValidationError({"detail": "A final review cannot be changed."})


class LetterTemplateViewSet(RecordViewSet):
    area, audit_name = "letters", "talent.template"
    serializer_class = model_serializer(LetterTemplate, ["name", "body"])

    def get_queryset(self):
        return LetterTemplate.objects.order_by("name")

    def check_record(self, data, instance):
        require_company_wide(self.request.user)


class PoshComplaintViewSet(RecordViewSet):
    area, audit_name = "posh", "talent.posh"
    serializer_class = model_serializer(
        PoshComplaint,
        ["received_on", "complainant", "respondent", "details", "outcome", "status", "closed_on"],
        read_only=["closed_on"],
        complainant=serializers.CharField(max_length=120),
        respondent=serializers.CharField(max_length=120),
        details=serializers.CharField(max_length=4000),
        outcome=serializers.CharField(max_length=4000, required=False, allow_blank=True),
    )

    @property
    def permission_map(self):
        return dict.fromkeys(("list", "create", "partial_update"), "posh.manage")

    def get_queryset(self):
        return PoshComplaint.objects.order_by("-received_on", "-created_at")

    def check_record(self, data, instance):
        closing = _value(data, instance, "status") == PoshComplaint.Status.CLOSED
        if closing and not _value(data, instance, "outcome"):
            raise serializers.ValidationError({"outcome": "Record the outcome before closing."})

    def _save(self, serializer, verb, **extra):
        status = serializer.validated_data.get("status")
        if status:
            extra["closed_on"] = timezone.localdate() if status == PoshComplaint.Status.CLOSED else None
        super()._save(serializer, verb, **extra)


def _letter(request, person_id, template_id):
    person = get_visible_person(request.user, person_id)
    template = get_object_or_404(LetterTemplate, pk=template_id)
    job = (
        Employment.objects.filter(person=person).select_related("designation", "plant").order_by("-valid_from").first()
    )
    values = {
        "name": person.full_name,
        "employee_code": person.employee_code,
        "designation": job.designation.name if job else "",
        "plant": job.plant.name if job else "",
        "joined_on": f"{person.joined_on:%d %B %Y}" if person.joined_on else "",
        "last_working_day": f"{person.exited_on:%d %B %Y}" if person.exited_on else "",
        "today": f"{timezone.localdate():%d %B %Y}",
    }
    text = template.body
    for key, value in values.items():  # plain replacement: a template can never reach into objects
        text = text.replace("{" + key + "}", value)
    return person, template, text


class Letter(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "people.manage"}

    def get(self, request, person_id, pk):
        _, template, text = _letter(request, person_id, pk)
        return Response({"name": template.name, "text": text})


class LetterPdf(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "people.manage"}

    def get(self, request, person_id, pk):
        person, template, text = _letter(request, person_id, pk)
        styles = getSampleStyleSheet()
        out = BytesIO()
        story = [Paragraph(escape(template.name), styles["Title"]), Spacer(1, 8 * mm)]
        for block in text.split("\n\n"):
            story += [Paragraph(escape(block).replace("\n", "<br/>"), styles["BodyText"]), Spacer(1, 4 * mm)]
        SimpleDocTemplate(out, pagesize=A4, title=template.name).build(story)
        audit.record(
            actor=request.user, action="talent.letter.issue", object_type="people.person", object_id=person.id,
            changes={"letter": template.name},
        )  # fmt: skip
        response = HttpResponse(out.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="letter-{person.employee_code}.pdf"'
        return response
