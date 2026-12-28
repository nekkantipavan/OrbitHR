from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services as access
from apps.accounts.models import User, UserDepartment, UserPlant
from apps.accounts.permissions import PermissionByAction, PermissionByMethod
from apps.accounts.scope import in_plants
from apps.core import audit

from .models import Designation, OrgUnit, Plant
from .serializers import DesignationSerializer, OrgUnitSerializer, PlantSerializer

ORG_VIEW = {"list": "org.view", "retrieve": "org.view"}


class PlantViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Plant.objects.order_by("name")
    serializer_class = PlantSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW  # small reference lists feed dropdowns

    def get_queryset(self):
        return in_plants(super().get_queryset(), self.request.user, "id")


class OrgUnitViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = OrgUnit.objects.order_by("name")
    serializer_class = OrgUnitSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW

    def get_queryset(self):
        scope = access.plant_scope(self.request.user)
        units = super().get_queryset()
        return units if scope is None else units.filter(Q(plant_id__in=scope) | Q(plant__isnull=True))


class DesignationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Designation.objects.order_by("name")
    serializer_class = DesignationSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW


class PlantScopeInput(serializers.Serializer):
    plants = serializers.ListField(child=serializers.UUIDField())


class DepartmentScopeInput(serializers.Serializer):
    departments = serializers.ListField(child=serializers.UUIDField())


class UserDepartments(APIView):
    """Which departments a login is limited to (their sections and lines come with them); empty means all."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "access.manage", "PUT": "access.manage"}

    def get(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        return Response({"departments": sorted(str(x.org_unit_id) for x in user.department_links.all())})

    @transaction.atomic
    def put(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        data = DepartmentScopeInput(data=request.data)
        data.is_valid(raise_exception=True)
        wanted = set(data.validated_data["departments"])
        if OrgUnit.objects.filter(id__in=wanted).count() != len(wanted):
            raise serializers.ValidationError({"departments": "One of these departments does not exist."})
        if wanted and user.id == request.user.id:
            raise serializers.ValidationError({"detail": "You cannot limit your own login."})
        UserDepartment.objects.filter(user=user).delete()
        for unit_id in wanted:
            UserDepartment.objects.create(user=user, org_unit_id=unit_id)
        try:
            access.ensure_an_administrator_remains()
        except access.AccessError as exc:
            raise serializers.ValidationError({"detail": str(exc)}) from exc
        departments = sorted(str(u) for u in wanted)
        audit.record(
            actor=request.user,
            action="access.user.departments",
            object_type="accounts.user",
            object_id=user.id,
            changes={"username": user.username, "departments": departments},
        )
        return Response({"departments": departments})


class UserPlants(APIView):
    """Which plants a login is limited to; an empty list means every plant."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "access.manage", "PUT": "access.manage"}

    def get(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        return Response({"plants": sorted(str(x.plant_id) for x in user.plant_links.all())})

    @transaction.atomic
    def put(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        data = PlantScopeInput(data=request.data)
        data.is_valid(raise_exception=True)
        wanted = set(data.validated_data["plants"])
        # row-level security hides other companies' plants, so theirs count as unknown
        if Plant.objects.filter(id__in=wanted).count() != len(wanted):
            raise serializers.ValidationError({"plants": "One of these plants does not exist."})
        if wanted and user.id == request.user.id:
            raise serializers.ValidationError({"detail": "You cannot limit your own login."})
        UserPlant.objects.filter(user=user).delete()
        for plant_id in wanted:
            UserPlant.objects.create(user=user, plant_id=plant_id)
        try:
            access.ensure_an_administrator_remains()
        except access.AccessError as exc:
            raise serializers.ValidationError({"detail": str(exc)}) from exc
        plants = sorted(str(p) for p in wanted)
        audit.record(
            actor=request.user,
            action="access.user.plants",
            object_type="accounts.user",
            object_id=user.id,
            changes={"username": user.username, "plants": plants},
        )
        return Response({"plants": plants})
