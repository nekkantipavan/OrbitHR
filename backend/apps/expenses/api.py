from decimal import Decimal

from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.core import audit
from apps.people.document_serializers import MAX_BYTES, detect
from apps.people.models import Person
from apps.people.selectors import get_visible_person, visible_people

from .models import ExpenseClaim


class ClaimInput(serializers.Serializer):
    person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all())
    spent_on = serializers.DateField()
    category = serializers.CharField(max_length=60)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


def claim_json(c: ExpenseClaim) -> dict:
    return {
        "id": str(c.id),
        "person": {"id": str(c.person_id), "employee_code": c.person.employee_code, "name": c.person.full_name},
        "spent_on": c.spent_on,
        "category": c.category,
        "amount": f"{c.amount:.2f}",
        "description": c.description,
        "status": c.status,
        "requested_by_id": str(c.requested_by_id),
        "has_receipt": bool(c.receipt),
        "receipt_name": c.receipt_name,
    }


def visible_claims(user):
    rows = ExpenseClaim.objects.select_related("person")
    return rows.filter(person_id__in=visible_people(user).values("pk"))


def _audit(request, action, claim):
    audit.record(
        actor=request.user, action=f"expenses.claim.{action}", object_type="expenses.claim", object_id=claim.id,
        changes={"person": claim.person.employee_code},
    )  # fmt: skip


class ClaimList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "expenses.view", "POST": "expenses.request"}

    def get(self, request):
        return Response([claim_json(c) for c in visible_claims(request.user)[:200]])

    @transaction.atomic
    def post(self, request):
        data = ClaimInput(data=request.data)
        data.is_valid(raise_exception=True)
        get_visible_person(request.user, data.validated_data["person"].id)
        claim = ExpenseClaim.objects.create(**data.validated_data, requested_by_id=request.user.id)
        _audit(request, "create", claim)
        return Response(claim_json(claim), status=status.HTTP_201_CREATED)


def _locked(request, pk) -> ExpenseClaim:
    return get_object_or_404(visible_claims(request.user).select_for_update(of=("self",)), pk=pk)


class ClaimDecide(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "expenses.approve"}

    @transaction.atomic
    def post(self, request, pk):
        claim = _locked(request, pk)
        decision = request.data.get("decision")
        if decision not in ("approve", "reject"):
            raise serializers.ValidationError({"decision": "Choose approve or reject."})
        if claim.status != ExpenseClaim.Status.PENDING:
            raise serializers.ValidationError({"detail": "This claim has already been decided."})
        if claim.requested_by_id == request.user.id:
            raise PermissionDenied("Someone else has to decide a claim you entered.")
        claim.status = "approved" if decision == "approve" else "rejected"
        claim.decided_by_id, claim.decided_at = request.user.id, timezone.now()
        claim.save()
        _audit(request, decision, claim)
        return Response(claim_json(claim))


class ClaimPaid(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "expenses.approve"}

    @transaction.atomic
    def post(self, request, pk):
        claim = _locked(request, pk)
        if claim.status != ExpenseClaim.Status.APPROVED:
            raise serializers.ValidationError({"detail": "Only an approved claim can be marked paid."})
        claim.status = ExpenseClaim.Status.PAID
        claim.save()
        _audit(request, "paid", claim)
        return Response(claim_json(claim))


class ClaimReceipt(APIView):
    """One receipt (PDF, PNG or JPG, up to 5 MB) per claim. Private: served only through this permission check."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "expenses.view", "POST": "expenses.request"}

    def get(self, request, pk):
        claim = get_object_or_404(visible_claims(request.user), pk=pk)
        if not claim.receipt:
            raise Http404
        response = FileResponse(
            claim.receipt.open("rb"), as_attachment=True, filename=claim.receipt_name, content_type=claim.receipt_type
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    @transaction.atomic
    def post(self, request, pk):
        claim = _locked(request, pk)
        if claim.status != ExpenseClaim.Status.PENDING:
            raise serializers.ValidationError({"detail": "A decided claim cannot change its receipt."})
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Choose a file."})
        if upload.size > MAX_BYTES:
            raise serializers.ValidationError({"file": "The file is larger than 5 MB."})
        content_type = detect(upload)
        old_name = claim.receipt.name
        claim.receipt.save(upload.name, upload, save=False)
        claim.receipt_name, claim.receipt_type = upload.name[:255], content_type
        claim.save()
        if old_name and old_name != claim.receipt.name:
            claim.receipt.storage.delete(old_name)
        _audit(request, "receipt", claim)
        return Response(claim_json(claim))
