from rest_framework import viewsets

from apps.accounts.permissions import PermissionByAction

from .models import Designation, OrgUnit, Plant
from .serializers import DesignationSerializer, OrgUnitSerializer, PlantSerializer

ORG_VIEW = {"list": "org.view", "retrieve": "org.view"}


class PlantViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Plant.objects.order_by("name")
    serializer_class = PlantSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW  # small reference lists feed dropdowns


class OrgUnitViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = OrgUnit.objects.order_by("name")
    serializer_class = OrgUnitSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW


class DesignationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Designation.objects.order_by("name")
    serializer_class = DesignationSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = ORG_VIEW
