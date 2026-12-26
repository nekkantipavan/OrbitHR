from rest_framework import viewsets

from .models import Designation, OrgUnit, Plant
from .serializers import DesignationSerializer, OrgUnitSerializer, PlantSerializer


class PlantViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Plant.objects.order_by("name")
    serializer_class = PlantSerializer
    pagination_class = None  # small reference lists feed dropdowns


class OrgUnitViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = OrgUnit.objects.order_by("name")
    serializer_class = OrgUnitSerializer
    pagination_class = None


class DesignationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Designation.objects.order_by("name")
    serializer_class = DesignationSerializer
    pagination_class = None
