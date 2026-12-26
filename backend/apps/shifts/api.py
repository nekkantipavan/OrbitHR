from django.db import transaction
from rest_framework import mixins, viewsets

from apps.accounts.permissions import PermissionByAction
from apps.core import audit

from . import services
from .models import RotationPattern, Shift
from .serializers import PatternSerializer, ShiftSerializer


class _Audited:
    object_type = ""

    def _audit(self, action, obj, changes):
        audit.record(
            actor=self.request.user,
            action=f"{self.object_type}.{action}",
            object_type=self.object_type,
            object_id=obj.id,
            changes=changes,
        )


class ShiftViewSet(
    _Audited,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Shifts are never deleted (jobs and history point at them); stop using one by deactivating it."""

    object_type = "shifts.shift"
    serializer_class = ShiftSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {
        "list": "shifts.view",
        "retrieve": "shifts.view",
        "create": "shifts.manage",
        "partial_update": "shifts.manage",
    }

    def get_queryset(self):
        return Shift.objects.order_by("code")

    @transaction.atomic
    def perform_create(self, serializer):
        shift = serializer.save()
        self._audit("create", shift, {"code": shift.code})

    @transaction.atomic
    def perform_update(self, serializer):
        old = serializer.instance
        changed = sorted(f for f, v in serializer.validated_data.items() if getattr(old, f) != v)
        shift = serializer.save()
        if changed:
            self._audit("update", shift, {"code": shift.code, "fields": changed})


class PatternViewSet(
    _Audited,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    object_type = "shifts.pattern"
    serializer_class = PatternSerializer
    pagination_class = None
    permission_classes = [PermissionByAction]
    permission_map = {
        "list": "shifts.view",
        "retrieve": "shifts.view",
        "create": "shifts.manage",
        "partial_update": "shifts.manage",
    }

    def get_queryset(self):
        return RotationPattern.objects.prefetch_related("steps__shift").order_by("name")

    @transaction.atomic
    def perform_create(self, serializer):
        steps = serializer.validated_data.pop("steps")
        pattern = serializer.save()
        services.set_steps(pattern, steps)
        self._audit("create", pattern, {"name": pattern.name, "steps": [s.code for s in steps]})

    @transaction.atomic
    def perform_update(self, serializer):
        steps = serializer.validated_data.pop("steps", None)
        pattern = serializer.save()
        if steps is not None:
            services.set_steps(pattern, steps)
        self._audit("update", pattern, {"name": pattern.name, "steps": [s.code for s in steps] if steps else None})
