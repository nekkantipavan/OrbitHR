from django.contrib.auth import authenticate, login, logout, password_validation, update_session_auth_hash
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.core import audit
from apps.core.models import Tenant
from common.middleware import TENANT_SESSION_KEY
from common.tenancy import set_current_tenant

from .services import permissions_for

INVALID = {"detail": "Invalid company, username or password."}


class CsrfOnlySessionAuthentication(SessionAuthentication):
    """Enforces CSRF on endpoints that have no logged-in user yet (login).

    DRF only checks CSRF for authenticated sessions, which would leave login open to
    login-CSRF. This authenticator checks the token and never authenticates anyone.
    """

    def authenticate(self, request):
        self.enforce_csrf(request)
        return None


class LoginSerializer(serializers.Serializer):
    tenant = serializers.CharField(max_length=40)
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class MeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    username = serializers.CharField()
    email = serializers.EmailField()
    person_id = serializers.UUIDField(allow_null=True)
    tenant = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    def get_permissions(self, user):
        return sorted(permissions_for(user))

    def get_tenant(self, user):
        return {"id": str(user.tenant_id), "code": user.tenant.code, "name": user.tenant.name}


@ensure_csrf_cookie
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def csrf(_request):
    """The single-page app calls this once so the browser holds a CSRF cookie."""
    return Response(status=204)


@api_view(["POST"])
@authentication_classes([CsrfOnlySessionAuthentication])
@permission_classes([AllowAny])
def login_view(request):
    data = LoginSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    tenant = Tenant.objects.filter(
        code=data.validated_data["tenant"].strip().lower(), status=Tenant.Status.ACTIVE
    ).first()
    if tenant is None:
        return Response(INVALID, status=401)  # same answer as a wrong password
    set_current_tenant(tenant.id)
    user = authenticate(
        request._request,
        username=data.validated_data["username"],
        password=data.validated_data["password"],
    )
    if user is None:
        return Response(INVALID, status=401)
    login(request._request, user)
    request._request.session[TENANT_SESSION_KEY] = str(tenant.id)
    return Response(MeSerializer(user).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request._request)
    return Response(status=204)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(MeSerializer(request.user).data)


class PasswordChange(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def change_password(request):
    """Your own password. The current one is asked for, so an unattended screen cannot take over the login."""
    data = PasswordChange(data=request.data)
    data.is_valid(raise_exception=True)
    user = request.user
    if not user.check_password(data.validated_data["current_password"]):
        raise serializers.ValidationError({"current_password": "That is not your current password."})
    try:
        password_validation.validate_password(data.validated_data["new_password"], user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc
    user.set_password(data.validated_data["new_password"])
    user.save(update_fields=["password", "updated_at"])
    update_session_auth_hash(request._request, user)  # this session stays; other sessions are signed out
    audit.record(
        actor=user, action="access.password.change", object_type="accounts.user", object_id=user.id, changes={}
    )
    return Response(status=204)
