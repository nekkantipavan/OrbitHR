from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.accounts.services import plant_scope
from apps.core import audit
from apps.people.selectors import get_visible_person, visible_people

from .models import Asset, AssetIssue


def _holder(asset: Asset):
    for issue in asset.issues.all():
        if issue.returned_on is None:
            return issue
    return None


def asset_json(a: Asset) -> dict:
    issue = _holder(a)
    return {
        "id": str(a.id),
        "tag": a.tag,
        "kind": a.kind,
        "make_model": a.make_model,
        "serial_no": a.serial_no,
        "notes": a.notes,
        "status": "retired" if a.is_retired else "issued" if issue else "in_stock",
        "holder": None
        if issue is None
        else {"id": str(issue.person_id), "employee_code": issue.person.employee_code, "name": issue.person.full_name},
        "issue_id": str(issue.id) if issue else None,
    }


def issue_json(i: AssetIssue) -> dict:
    return {
        "id": str(i.id),
        "asset": {"id": str(i.asset_id), "tag": i.asset.tag, "kind": i.asset.kind, "make_model": i.asset.make_model},
        "issued_on": i.issued_on,
        "returned_on": i.returned_on,
        "note": i.note,
        "condition_back": i.condition_back,
    }


def _assets():
    return Asset.objects.prefetch_related("issues__person")


def visible_assets(user):
    """Stock and what the user's own people hold; a login limited to some plants does not see other plants' kit."""
    rows = _assets()
    if plant_scope(user) is None:
        return rows
    mine = visible_people(user).values("pk")
    others = AssetIssue.objects.filter(returned_on__isnull=True).exclude(person_id__in=mine)
    return rows.exclude(pk__in=others.values("asset_id"))


class AssetInput(serializers.Serializer):
    tag = serializers.CharField(max_length=40)
    kind = serializers.CharField(max_length=60)
    make_model = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    serial_no = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


def _audit(request, action, asset, **extra):
    audit.record(
        actor=request.user, action=f"assets.asset.{action}", object_type="assets.asset", object_id=asset.id,
        changes={"tag": asset.tag, **extra},
    )  # fmt: skip


class AssetList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "assets.view", "POST": "assets.manage"}

    def get(self, request):
        return Response([asset_json(a) for a in visible_assets(request.user)[:500]])

    @transaction.atomic
    def post(self, request):
        data = AssetInput(data=request.data)
        data.is_valid(raise_exception=True)
        if Asset.objects.filter(tag=data.validated_data["tag"]).exists():
            raise serializers.ValidationError({"tag": "This tag is already in use."})
        asset = Asset.objects.create(**data.validated_data)
        _audit(request, "create", asset)
        return Response(asset_json(_assets().get(pk=asset.pk)), status=status.HTTP_201_CREATED)


class AssetDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"PATCH": "assets.manage"}

    @transaction.atomic
    def patch(self, request, pk):
        asset = get_object_or_404(visible_assets(request.user), pk=pk)
        if "is_retired" in request.data:
            retire = bool(request.data["is_retired"])
            if retire and _holder(asset):
                raise serializers.ValidationError({"detail": "Someone still holds this asset. Take it back first."})
            asset.is_retired = retire
        for field in ("kind", "make_model", "serial_no", "notes"):
            if field in request.data:
                setattr(asset, field, str(request.data[field])[:300])
        asset.save()
        _audit(request, "update", asset)
        return Response(asset_json(_assets().get(pk=asset.pk)))


class PersonAssets(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "assets.view", "POST": "assets.manage"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        rows = AssetIssue.objects.filter(person=person).select_related("asset")
        return Response([issue_json(i) for i in rows])

    @transaction.atomic
    def post(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        asset = get_object_or_404(
            visible_assets(request.user).select_for_update(of=("self",)), pk=request.data.get("asset")
        )
        if asset.is_retired:
            raise serializers.ValidationError({"asset": "This asset is retired."})
        if _holder(asset):
            raise serializers.ValidationError({"asset": "This asset is already issued to someone."})
        issued_on = serializers.DateField(default=timezone.localdate).run_validation(
            request.data.get("issued_on", serializers.empty)
        )
        try:
            issue = AssetIssue.objects.create(
                asset=asset, person=person, issued_on=issued_on,
                note=str(request.data.get("note", ""))[:300], issued_by_id=request.user.id,
            )  # fmt: skip
        except IntegrityError as error:
            raise serializers.ValidationError({"asset": "This asset is already issued to someone."}) from error
        _audit(request, "issue", asset, person=person.employee_code)
        return Response(issue_json(issue), status=status.HTTP_201_CREATED)


class ReturnAsset(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "assets.manage"}

    @transaction.atomic
    def post(self, request, pk):
        mine = visible_people(request.user).values("pk")
        issue = get_object_or_404(
            AssetIssue.objects.select_for_update(of=("self",)).select_related("asset", "person"),
            pk=pk,
            person_id__in=mine,
        )
        if issue.returned_on is not None:
            raise serializers.ValidationError({"detail": "This asset has already been returned."})
        returned_on = serializers.DateField(default=timezone.localdate).run_validation(
            request.data.get("returned_on", serializers.empty)
        )
        if returned_on < issue.issued_on:
            raise serializers.ValidationError({"returned_on": "It cannot be returned before it was issued."})
        issue.returned_on, issue.returned_by_id = returned_on, request.user.id
        issue.condition_back = str(request.data.get("condition", ""))[:300]
        issue.save()
        _audit(request, "return", issue.asset, person=issue.person.employee_code)
        return Response(issue_json(issue))
