from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.models import AuditLog

from . import services
from .catalog import PERMISSIONS
from .models import Role, User, UserRole
from .permissions import PermissionByAction, PermissionByMethod


class Refused(APIException):
    status_code = 400
    default_detail = "That change is not allowed."


def _access(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except services.AccessError as exc:
        raise Refused(str(exc)) from exc


def _ensure_an_administrator_remains():
    _access(services.ensure_an_administrator_remains)


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "code", "name", "is_system", "permissions"]

    def get_permissions(self, role):
        return sorted(grant.permission for grant in role.grants.all())


class RoleInput(serializers.Serializer):
    name = serializers.CharField(max_length=80, required=False)
    permissions = serializers.ListField(child=serializers.CharField(), required=False)


class RoleViewSet(viewsets.ViewSet):
    permission_classes = [PermissionByAction]
    permission_map = {
        "list": "access.manage",
        "retrieve": "access.manage",
        "create": "access.manage",
        "partial_update": "access.manage",
        "destroy": "access.manage",
    }

    def _qs(self):
        return Role.objects.prefetch_related("grants").order_by("name")

    def _get(self, pk):
        from django.shortcuts import get_object_or_404

        return get_object_or_404(self._qs(), pk=pk)

    def list(self, request):
        return Response(RoleSerializer(self._qs(), many=True).data)

    def retrieve(self, request, pk=None):
        return Response(RoleSerializer(self._get(pk)).data)

    @transaction.atomic
    def create(self, request):
        data = RoleInput(data=request.data)
        data.is_valid(raise_exception=True)
        name = (data.validated_data.get("name") or "").strip()
        code = slugify(name)[:40]
        if not code:
            raise Refused("A role needs a name.")
        if Role.objects.filter(code=code).exists():
            raise Refused("There is already a role with that name.")
        role = Role.objects.create(code=code, name=name)
        _access(services.set_role_permissions, role, data.validated_data.get("permissions", []))
        audit.record(
            actor=request.user, action="access.role.create", object_type="accounts.role", object_id=role.id,
            changes={"code": code, "permissions": sorted(data.validated_data.get("permissions", []))},
        )  # fmt: skip
        return Response(RoleSerializer(self._get(role.id)).data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def partial_update(self, request, pk=None):
        role = self._get(pk)
        if role.is_system:
            raise Refused("Built-in roles cannot be changed. Make a new role instead.")
        data = RoleInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        if "name" in data.validated_data:
            role.name = data.validated_data["name"].strip()
            role.save(update_fields=["name", "updated_at"])
        if "permissions" in data.validated_data:
            _access(services.set_role_permissions, role, data.validated_data["permissions"])
        _ensure_an_administrator_remains()
        audit.record(
            actor=request.user, action="access.role.update", object_type="accounts.role", object_id=role.id,
            changes={"code": role.code, "permissions": sorted(data.validated_data.get("permissions", []))},
        )  # fmt: skip
        return Response(RoleSerializer(self._get(role.id)).data)

    @transaction.atomic
    def destroy(self, request, pk=None):
        role = self._get(pk)
        if role.is_system:
            raise Refused("Built-in roles cannot be removed.")
        if UserRole.objects.filter(role=role).exists():
            raise Refused("Someone still holds this role. Take it off them first.")
        code, role_id = role.code, role.id
        role.delete()
        audit.record(
            actor=request.user, action="access.role.delete", object_type="accounts.role", object_id=role_id,
            changes={"code": code},
        )  # fmt: skip
        return Response(status=status.HTTP_204_NO_CONTENT)


class PermissionList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "access.manage"}

    def get(self, request):
        return Response([{"key": k, "description": v} for k, v in PERMISSIONS.items()])


def _password_errors(password: str, user=None) -> None:
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"password": list(exc.messages)}) from exc


class UserInput(serializers.Serializer):
    username = serializers.CharField(max_length=150, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(required=False, write_only=True)
    is_active = serializers.BooleanField(required=False)
    roles = serializers.ListField(child=serializers.CharField(), required=False)


def user_json(user: User) -> dict:
    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "is_active": user.is_active,
        "person_id": str(user.person_id) if user.person_id else None,
        "roles": sorted(link.role.code for link in user.role_links.all()),
        "plants": sorted(str(link.plant_id) for link in user.plant_links.all()),
        "departments": sorted(str(link.org_unit_id) for link in user.department_links.all()),
    }


class UserViewSet(viewsets.ViewSet):
    permission_classes = [PermissionByAction]
    permission_map = {
        "list": "access.manage",
        "retrieve": "access.manage",
        "create": "access.manage",
        "partial_update": "access.manage",
        "password": "access.manage",
        "mfa_reset": "access.manage",
    }

    def _qs(self):
        return User.objects.prefetch_related("role_links__role", "plant_links", "department_links").order_by("username")

    def _get(self, pk):
        from django.shortcuts import get_object_or_404

        return get_object_or_404(self._qs(), pk=pk)

    def list(self, request):
        return Response([user_json(u) for u in self._qs()])

    def retrieve(self, request, pk=None):
        return Response(user_json(self._get(pk)))

    @transaction.atomic
    def create(self, request):
        data = UserInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        if not v.get("username") or not v.get("password"):
            raise Refused("A username and a password are needed.")
        if User.objects.filter(username=v["username"]).exists():
            raise Refused("That username is taken.")
        _password_errors(v["password"], User(username=v["username"], email=v.get("email", "")))
        user = User.objects.create_user(request.user.tenant, v["username"], v["password"], email=v.get("email", ""))
        for code in v.get("roles", []):
            _access(services.grant_role, user, code, actor=request.user)
        audit.record(
            actor=request.user, action="access.user.create", object_type="accounts.user", object_id=user.id,
            changes={"username": user.username, "roles": sorted(v.get("roles", []))},
        )  # fmt: skip
        return Response(user_json(self._get(user.id)), status=status.HTTP_201_CREATED)

    @transaction.atomic
    def partial_update(self, request, pk=None):
        user = self._get(pk)
        data = UserInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        changes = {}
        if "email" in v:
            user.email = v["email"]
            changes["email"] = "changed"
        if "is_active" in v and v["is_active"] != user.is_active:
            if not v["is_active"] and user.id == request.user.id:
                raise Refused("You cannot switch off your own login.")
            user.is_active = v["is_active"]
            changes["is_active"] = v["is_active"]
        user.save(update_fields=["email", "is_active", "updated_at"])
        if "roles" in v:
            wanted = set(v["roles"])
            current = {link.role.code for link in user.role_links.all()}
            for code in wanted - current:
                _access(services.grant_role, user, code, actor=request.user)
            for code in current - wanted:
                _access(services.revoke_role, user, code, actor=request.user)
            changes["roles"] = sorted(wanted)
        _ensure_an_administrator_remains()
        if changes:
            audit.record(
                actor=request.user, action="access.user.update", object_type="accounts.user", object_id=user.id,
                changes={"username": user.username, **changes},
            )  # fmt: skip
        return Response(user_json(self._get(user.id)))

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def password(self, request, pk=None):
        user = self._get(pk)
        password = request.data.get("password", "")
        _password_errors(password, user)
        user.set_password(password)
        user.save(update_fields=["password", "updated_at"])
        audit.record(
            actor=request.user, action="access.user.password_reset", object_type="accounts.user", object_id=user.id,
            changes={"username": user.username},
        )  # fmt: skip
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="mfa-reset")
    @transaction.atomic
    def mfa_reset(self, request, pk=None):
        """For a lost phone: switch off two-step sign-in for this login so they can sign in and set it up again."""
        from .views import clear_mfa

        user = self._get(pk)
        clear_mfa(user)
        audit.record(
            actor=request.user, action="access.user.mfa_reset", object_type="accounts.user", object_id=user.id,
            changes={"username": user.username},
        )  # fmt: skip
        return Response(status=status.HTTP_204_NO_CONTENT)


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
