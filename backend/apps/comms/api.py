from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.accounts.scope import require_plant
from apps.accounts.services import permissions_for
from apps.core import audit
from apps.people.models import Employment, Person
from apps.people.selectors import visible_people

from .models import Announcement, DocumentRequest, Ticket, TicketNote


def _own_person(request) -> Person:
    if not request.user.person_id:
        raise NotFound("This login is not linked to an employee.")
    return get_object_or_404(Person, pk=request.user.person_id)


def note_json(n: TicketNote) -> dict:
    return {
        "id": str(n.id),
        "author": n.author_name,
        "body": n.body,
        "internal": n.internal,
        "created_at": n.created_at,
    }


def ticket_json(t: Ticket, notes: bool = False, staff: bool = False) -> dict:
    data = {
        "id": str(t.id),
        "person": {"id": str(t.person_id), "employee_code": t.person.employee_code, "name": t.person.full_name},
        "category": t.category,
        "subject": t.subject,
        "body": t.body,
        "status": t.status,
        "priority": t.priority,
        "assigned_to_id": str(t.assigned_to_id) if t.assigned_to_id else None,
        "created_at": t.created_at,
        "resolved_at": t.resolved_at,
    }
    if notes:
        data["notes"] = [note_json(n) for n in t.notes.all() if staff or not n.internal]
    return data


class TicketInput(serializers.Serializer):
    category = serializers.CharField(max_length=60)
    subject = serializers.CharField(max_length=160)
    body = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")


class NoteInput(serializers.Serializer):
    body = serializers.CharField(max_length=4000)
    internal = serializers.BooleanField(required=False, default=False)


def _tickets():
    return Ticket.objects.select_related("person").prefetch_related("notes")


class MyTickets(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        person = _own_person(request)
        return Response([ticket_json(t) for t in _tickets().filter(person=person)[:100]])

    @transaction.atomic
    def post(self, request):
        person = _own_person(request)
        data = TicketInput(data=request.data)
        data.is_valid(raise_exception=True)
        t = Ticket.objects.create(person=person, **data.validated_data)
        audit.record(
            actor=request.user, action="helpdesk.ticket.create", object_type="comms.ticket", object_id=t.id,
            changes={"category": t.category},
        )  # fmt: skip
        return Response(ticket_json(_tickets().get(pk=t.pk)), status=status.HTTP_201_CREATED)


class MyTicket(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        t = get_object_or_404(_tickets(), pk=pk, person=_own_person(request))
        return Response(ticket_json(t, notes=True))


class MyTicketNotes(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        t = get_object_or_404(_tickets(), pk=pk, person=_own_person(request))
        data = NoteInput(data=request.data)
        data.is_valid(raise_exception=True)
        n = TicketNote.objects.create(
            ticket=t, author_id=request.user.id, author_name=t.person.full_name, body=data.validated_data["body"]
        )
        return Response(note_json(n), status=status.HTTP_201_CREATED)


class TicketList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "helpdesk.view"}

    def get(self, request):
        rows = _tickets().filter(person_id__in=visible_people(request.user).values("pk"))
        if request.query_params.get("status"):
            rows = rows.filter(status=request.query_params["status"])
        return Response([ticket_json(t) for t in rows[:200]])


class TicketDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "helpdesk.view", "PATCH": "helpdesk.manage"}

    def _get(self, request, pk):
        return get_object_or_404(_tickets(), pk=pk, person_id__in=visible_people(request.user).values("pk"))

    def get(self, request, pk):
        return Response(ticket_json(self._get(request, pk), notes=True, staff=True))

    @transaction.atomic
    def patch(self, request, pk):
        t = self._get(request, pk)
        if "status" in request.data:
            if request.data["status"] not in Ticket.Status.values:
                raise serializers.ValidationError({"status": "Choose open, in_progress, resolved or closed."})
            t.status = request.data["status"]
            t.resolved_at = timezone.now() if t.status in ("resolved", "closed") else None
        if "priority" in request.data:
            if request.data["priority"] not in Ticket.Priority.values:
                raise serializers.ValidationError({"priority": "Choose low, normal or high."})
            t.priority = request.data["priority"]
        if "assigned_to_id" in request.data:
            t.assigned_to_id = request.data["assigned_to_id"] or None
        t.save()
        audit.record(
            actor=request.user, action="helpdesk.ticket.update", object_type="comms.ticket", object_id=t.id,
            changes={"status": t.status, "priority": t.priority},
        )  # fmt: skip
        return Response(ticket_json(t, notes=True, staff=True))


class TicketNotes(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "helpdesk.manage"}

    @transaction.atomic
    def post(self, request, pk):
        t = get_object_or_404(_tickets(), pk=pk, person_id__in=visible_people(request.user).values("pk"))
        data = NoteInput(data=request.data)
        data.is_valid(raise_exception=True)
        n = TicketNote.objects.create(
            ticket=t, author_id=request.user.id, author_name=request.user.username, **data.validated_data
        )
        return Response(note_json(n), status=status.HTTP_201_CREATED)


def announcement_json(a: Announcement) -> dict:
    return {
        "id": str(a.id), "title": a.title, "body": a.body, "starts_on": a.starts_on, "ends_on": a.ends_on,
        "plant": str(a.plant_id) if a.plant_id else None, "created_at": a.created_at,
    }  # fmt: skip


class AnnouncementList(APIView):
    """Anyone signed in reads what is current for their plant; HR with `announcements.manage` posts."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = Announcement.objects.all()
        manage = "announcements.manage" in permissions_for(request.user)
        if not (manage and request.query_params.get("all")):
            today = timezone.localdate()
            rows = rows.filter(Q(starts_on__isnull=True) | Q(starts_on__lte=today)).filter(
                Q(ends_on__isnull=True) | Q(ends_on__gte=today)
            )
            if request.user.person_id:
                job = Employment.objects.filter(person_id=request.user.person_id, valid_to__isnull=True).first()
                rows = rows.filter(Q(plant__isnull=True) | Q(plant_id=job.plant_id if job else None))
        return Response([announcement_json(a) for a in rows[:100]])

    @transaction.atomic
    def post(self, request):
        if "announcements.manage" not in permissions_for(request.user):
            return Response({"detail": "You do not have permission."}, status=403)
        title = str(request.data.get("title", "")).strip()[:160]
        body = str(request.data.get("body", "")).strip()[:4000]
        if not title or not body:
            raise serializers.ValidationError({"title": "Give it a title and a message."})
        plant_id = request.data.get("plant") or None
        if plant_id:
            from apps.org.models import Plant

            require_plant(request.user, get_object_or_404(Plant, pk=plant_id).id)
        else:
            from apps.accounts.scope import require_company_wide

            require_company_wide(request.user)
        fields = {k: (request.data.get(k) or None) for k in ("starts_on", "ends_on")}
        fields = {k: serializers.DateField().run_validation(v) if v else None for k, v in fields.items()}
        a = Announcement.objects.create(
            title=title, body=body, plant_id=plant_id, created_by_id=request.user.id, **fields
        )
        audit.record(
            actor=request.user, action="announcements.create", object_type="comms.announcement", object_id=a.id,
            changes={"title": title},
        )  # fmt: skip
        return Response(announcement_json(a), status=status.HTTP_201_CREATED)


class AnnouncementDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"DELETE": "announcements.manage"}

    def delete(self, request, pk):
        get_object_or_404(Announcement, pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def request_json(r: DocumentRequest) -> dict:
    return {
        "id": str(r.id),
        "person": {"id": str(r.person_id), "employee_code": r.person.employee_code, "name": r.person.full_name},
        "kind": r.kind,
        "kind_label": r.get_kind_display(),
        "note": r.note,
        "status": r.status,
        "response": r.response,
        "created_at": r.created_at,
        "handled_at": r.handled_at,
    }


class MyDocumentRequests(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = DocumentRequest.objects.select_related("person").filter(person=_own_person(request))[:100]
        return Response([request_json(r) for r in rows])

    @transaction.atomic
    def post(self, request):
        person = _own_person(request)
        kind = request.data.get("kind")
        if kind not in DocumentRequest.Kind.values:
            raise serializers.ValidationError({"kind": "Choose the kind of document you need."})
        note = str(request.data.get("note") or "")[:500]
        r = DocumentRequest.objects.create(person=person, kind=kind, note=note)
        audit.record(
            actor=request.user, action="comms.document_request.create", object_type="comms.document_request",
            object_id=r.id, changes={"kind": kind},
        )  # fmt: skip
        return Response(request_json(r), status=status.HTTP_201_CREATED)


class DocumentRequestList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "helpdesk.view"}

    def get(self, request):
        rows = DocumentRequest.objects.select_related("person").filter(
            person_id__in=visible_people(request.user).values("pk")
        )
        if request.query_params.get("status"):
            rows = rows.filter(status=request.query_params["status"])
        if request.query_params.get("kind") == "id_card":
            rows = rows.filter(kind__startswith="id_card")
        return Response([request_json(r) for r in rows[:200]])


class DocumentRequestDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"PATCH": "helpdesk.manage"}

    @transaction.atomic
    def patch(self, request, pk):
        r = get_object_or_404(
            DocumentRequest.objects.select_related("person"),
            pk=pk,
            person_id__in=visible_people(request.user).values("pk"),
        )
        new = request.data.get("status")
        if new not in ("ready", "declined"):
            raise serializers.ValidationError({"status": "Choose ready or declined."})
        response = str(request.data.get("response") or "").strip()[:500]
        if new == "declined" and not response:
            raise serializers.ValidationError({"response": "Say why it is declined."})
        r.status, r.response = new, response
        r.handled_by_id, r.handled_at = request.user.id, timezone.now()
        r.save()
        audit.record(
            actor=request.user, action="comms.document_request.handle", object_type="comms.document_request",
            object_id=r.id, changes={"status": new},
        )  # fmt: skip
        return Response(request_json(r))
