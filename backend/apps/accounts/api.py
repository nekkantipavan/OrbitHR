from rest_framework import serializers, viewsets

from apps.core.models import AuditLog

from .models import Role
from .permissions import PermissionByAction


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "code", "name", "is_system", "permissions"]

    def get_permissions(self, role):
        return sorted(grant.permission for grant in role.grants.all())


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Role.objects.prefetch_related("grants").order_by("name")
    serializer_class = RoleSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {"list": "access.manage", "retrieve": "access.manage"}


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "actor_id", "action", "object_type", "object_id", "changes", "created_at"]


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [PermissionByAction]
    permission_map = {"list": "audit.view", "retrieve": "audit.view"}

    def get_queryset(self):
        queryset = AuditLog.objects.order_by("-created_at", "-id")
        params = self.request.query_params
        if params.get("object_id"):
            queryset = queryset.filter(object_id=params["object_id"])
        if params.get("action"):
            queryset = queryset.filter(action=params["action"])
        return queryset
