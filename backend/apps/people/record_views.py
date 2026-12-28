from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, parsers, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.core import audit

from .document_serializers import DocumentSerializer, detect
from .models import PersonBankAccount, PersonContact, PersonDocument, PersonStatutory
from .record_serializers import BankAccountSerializer, ContactSerializer, StatutorySerializer, mask
from .selectors import get_visible_person


class PersonScoped:
    """Finds the person from the URL. Row-level security makes another company's person a 404."""

    permission_classes = [PermissionByMethod]

    def person(self):
        return get_visible_person(self.request.user, self.kwargs["person_id"])


class ContactList(PersonScoped, generics.ListCreateAPIView):
    serializer_class = ContactSerializer
    pagination_class = None
    method_permissions = {"GET": "people.view", "POST": "people.manage"}

    def get_queryset(self):
        return PersonContact.objects.filter(person=self.person()).order_by("kind", "created_at")

    @transaction.atomic
    def perform_create(self, serializer):
        person = self.person()
        kind = serializer.validated_data["kind"]
        if serializer.validated_data.get("is_primary"):
            PersonContact.objects.filter(person=person, kind=kind).update(is_primary=False)
        contact = serializer.save(person=person)
        audit.record(
            actor=self.request.user,
            action="people.contact.add",
            object_type="people.person",
            object_id=person.id,
            changes={"kind": contact.kind},
        )


class ContactDetail(PersonScoped, generics.DestroyAPIView):
    method_permissions = {"DELETE": "people.manage"}

    def get_queryset(self):
        return PersonContact.objects.filter(person=self.person())

    @transaction.atomic
    def perform_destroy(self, contact):
        audit.record(
            actor=self.request.user,
            action="people.contact.remove",
            object_type="people.person",
            object_id=contact.person_id,
            changes={"kind": contact.kind},
        )
        contact.delete()


class StatutoryDetail(PersonScoped, APIView):
    method_permissions = {"GET": "people.sensitive.view", "PUT": "people.sensitive.manage"}

    def get(self, request, person_id):
        row = PersonStatutory.objects.filter(person=self.person()).first()
        return Response(StatutorySerializer(row or PersonStatutory()).data)

    @transaction.atomic
    def put(self, request, person_id):
        person = self.person()
        row, _ = PersonStatutory.objects.get_or_create(person=person, defaults={"tenant_id": person.tenant_id})
        serializer = StatutorySerializer(row, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # Log which fields changed, never their values: these are identity numbers.
        changed = sorted(f for f, v in serializer.validated_data.items() if getattr(row, f) != v)
        serializer.save()
        if changed:
            audit.record(
                actor=request.user,
                action="people.statutory.update",
                object_type="people.person",
                object_id=person.id,
                changes={"fields": changed},
            )
        return Response(serializer.data, status=status.HTTP_200_OK)


class BankAccountList(PersonScoped, generics.ListCreateAPIView):
    serializer_class = BankAccountSerializer
    pagination_class = None
    method_permissions = {"GET": "people.sensitive.view", "POST": "people.sensitive.manage"}

    def get_queryset(self):
        return PersonBankAccount.objects.filter(person=self.person()).order_by("created_at")

    def get_serializer_context(self):
        return super().get_serializer_context() | {"person": self.person()}

    @transaction.atomic
    def perform_create(self, serializer):
        person = self.person()
        if serializer.validated_data.get("is_primary"):
            PersonBankAccount.objects.filter(person=person, is_primary=True).update(is_primary=False)
        account = serializer.save(person=person)
        audit.record(
            actor=self.request.user,
            action="people.bank.add",
            object_type="people.person",
            object_id=person.id,
            changes={"bank": account.bank_name, "account": mask(account.account_number)[-4:]},
        )


class DocumentList(PersonScoped, generics.ListCreateAPIView):
    """Papers are as sensitive as the numbers on them, so they use the same permissions."""

    serializer_class = DocumentSerializer
    pagination_class = None
    parser_classes = [parsers.MultiPartParser]
    method_permissions = {"GET": "people.sensitive.view", "POST": "people.sensitive.manage"}

    def get_queryset(self):
        return PersonDocument.objects.filter(person=self.person()).order_by("-created_at")

    @transaction.atomic
    def perform_create(self, serializer):
        person = self.person()
        document = serializer.save(person=person, uploaded_by_id=self.request.user.id)
        audit.record(
            actor=self.request.user,
            action="people.document.add",
            object_type="people.person",
            object_id=person.id,
            changes={"doc_type": document.doc_type, "title": document.title},
        )


class DocumentDetail(PersonScoped, generics.DestroyAPIView):
    method_permissions = {"DELETE": "people.sensitive.manage"}

    def get_queryset(self):
        return PersonDocument.objects.filter(person=self.person())

    @transaction.atomic
    def perform_destroy(self, document):
        audit.record(
            actor=self.request.user,
            action="people.document.remove",
            object_type="people.person",
            object_id=document.person_id,
            changes={"doc_type": document.doc_type, "title": document.title},
        )
        stored = document.file
        document.delete()
        stored.delete(save=False)


class DocumentReview(PersonScoped, APIView):
    """HR checks a paper: verified, or rejected with the reason the employee needs to fix it."""

    method_permissions = {"POST": "people.sensitive.manage"}

    @transaction.atomic
    def post(self, request, person_id, pk):
        document = get_object_or_404(PersonDocument, pk=pk, person=self.person())
        decision = request.data.get("decision")
        note = str(request.data.get("note") or "").strip()[:300]
        if decision not in ("verified", "rejected"):
            return Response({"detail": "Choose verified or rejected."}, status=400)
        if decision == "rejected" and not note:
            return Response({"detail": "Say why it is rejected so it can be fixed."}, status=400)
        document.review_status = decision
        document.review_note = note if decision == "rejected" else ""
        document.reviewed_by_id = request.user.id
        document.reviewed_at = timezone.now()
        document.save(update_fields=["review_status", "review_note", "reviewed_by_id", "reviewed_at", "updated_at"])
        audit.record(
            actor=request.user,
            action="people.document.review",
            object_type="people.person",
            object_id=document.person_id,
            changes={"title": document.title, "decision": decision},
        )
        return Response(DocumentSerializer(document).data)


class DocumentDownload(PersonScoped, APIView):
    method_permissions = {"GET": "people.sensitive.view"}

    def get(self, request, person_id, pk):
        document = get_object_or_404(PersonDocument, pk=pk, person=self.person())
        response = FileResponse(
            document.file.open("rb"),
            as_attachment=True,
            filename=document.original_name,
            content_type=document.content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


PHOTO_MAX_BYTES = 2 * 1024 * 1024


class PersonPhoto(PersonScoped, APIView):
    """One picture per person. Shown to anyone who may see the person; kept private like documents."""

    parser_classes = [parsers.MultiPartParser]
    method_permissions = {"GET": "people.view", "PUT": "people.manage", "DELETE": "people.manage"}

    def get(self, request, person_id):
        person = self.person()
        if not person.photo:
            return Response(status=status.HTTP_404_NOT_FOUND)
        name = person.photo.name.lower()
        kind = "image/png" if name.endswith(".png") else "image/jpeg"
        response = FileResponse(person.photo.open("rb"), content_type=kind)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    @transaction.atomic
    def put(self, request, person_id):
        person = self.person()
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Choose a photo."})
        if upload.size > PHOTO_MAX_BYTES:
            raise serializers.ValidationError({"file": "The photo must be 2 MB or smaller."})
        if not upload.name.lower().endswith((".png", ".jpg", ".jpeg")):
            raise serializers.ValidationError({"file": "Upload a PNG or JPG photo."})
        detect(upload)
        old = person.photo.name if person.photo else None
        storage = person.photo.storage
        person.photo = upload
        person.save(update_fields=["photo", "updated_at"])
        if old:
            storage.delete(old)
        audit.record(
            actor=request.user, action="people.photo.set", object_type="people.person", object_id=person.id, changes={}
        )
        return Response({"has_photo": True})

    @transaction.atomic
    def delete(self, request, person_id):
        person = self.person()
        if person.photo:
            stored = person.photo
            person.photo = ""
            person.save(update_fields=["photo", "updated_at"])
            stored.storage.delete(stored.name)
            audit.record(
                actor=request.user,
                action="people.photo.remove",
                object_type="people.person",
                object_id=person.id,
                changes={},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
