import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth import authenticate, login, logout, password_validation, update_session_auth_hash
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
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

from . import totp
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
    code = serializers.CharField(max_length=12, required=False, allow_blank=True, default="")


class MeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    username = serializers.CharField()
    email = serializers.EmailField()
    person_id = serializers.UUIDField(allow_null=True)
    mfa_enabled = serializers.BooleanField(source="totp_enabled")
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
    if user.totp_enabled:
        code = data.validated_data["code"]
        if not code:
            return Response({"detail": "Enter the code from your authenticator app.", "mfa_required": True}, status=401)
        refused = _check_code_at_login(user, code)
        if refused is not None:
            return refused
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


MAX_FAILURES = 5
LOCK_MINUTES = 15


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").strip().lower().encode()).hexdigest()


def _new_recovery_codes() -> tuple[list[str], list[str]]:
    plain = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(8)]
    return plain, [_hash_recovery(c) for c in plain]


def _spend_code(user, code: str) -> bool:
    """True once for each valid code: a step at or before the last accepted one is refused. Recovery codes count too."""
    code = (code or "").strip()
    hashed = _hash_recovery(code)
    if hashed in (user.totp_recovery or []):
        user.totp_recovery = [h for h in user.totp_recovery if h != hashed]
        user.save(update_fields=["totp_recovery", "updated_at"])
        return True
    counter = totp.matching_counter(user.totp_secret, code)
    if counter is None or counter <= user.totp_last_counter:
        return False
    user.totp_last_counter = counter
    user.save(update_fields=["totp_last_counter", "updated_at"])
    return True


def _check_code_at_login(user, code: str) -> Response | None:
    """None when the code is good. Otherwise the refusal; too many misses lock the login for a while."""
    now = timezone.now()
    if user.totp_locked_until and user.totp_locked_until > now:
        return Response(
            {"detail": f"Too many wrong codes. Try again in {LOCK_MINUTES} minutes.", "mfa_required": True}, status=429
        )
    if _spend_code(user, code):
        if user.totp_failures:
            user.totp_failures, user.totp_locked_until = 0, None
            user.save(update_fields=["totp_failures", "totp_locked_until", "updated_at"])
        return None
    user.totp_failures += 1
    if user.totp_failures >= MAX_FAILURES:
        user.totp_failures, user.totp_locked_until = 0, now + timedelta(minutes=LOCK_MINUTES)
    user.save(update_fields=["totp_failures", "totp_locked_until", "updated_at"])
    return Response({"detail": "That code is not right, or was already used.", "mfa_required": True}, status=401)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mfa_setup(request):
    """Start two-step sign-in: make a secret for the authenticator app. It does nothing until confirmed."""
    user = request.user
    if user.totp_enabled:
        raise serializers.ValidationError({"detail": "Two-step sign-in is already on. Turn it off first."})
    user.totp_secret = totp.new_secret()
    user.save(update_fields=["totp_secret", "updated_at"])
    issuer = user.tenant.name
    return Response({"secret": user.totp_secret, "uri": totp.uri(user.totp_secret, user.username, issuer)})


class CodeInput(serializers.Serializer):
    code = serializers.CharField(max_length=12)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mfa_enable(request):
    data = CodeInput(data=request.data)
    data.is_valid(raise_exception=True)
    user = request.user
    if user.totp_enabled or not user.totp_secret:
        raise serializers.ValidationError({"code": "Start setup first."})
    if not _spend_code(user, data.validated_data["code"]):
        raise serializers.ValidationError(
            {"code": "That code is not right. Check the time on your phone and try again."}
        )
    plain, hashed = _new_recovery_codes()
    user.totp_enabled, user.totp_recovery = True, hashed
    user.save(update_fields=["totp_enabled", "totp_recovery", "updated_at"])
    audit.record(actor=user, action="access.mfa.enable", object_type="accounts.user", object_id=user.id, changes={})
    return Response({"recovery_codes": plain})  # shown once; only hashes are kept


class DisableInput(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    code = serializers.CharField(max_length=12)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mfa_disable(request):
    """Turning it off asks for the password and a fresh code, so a borrowed open screen cannot do it."""
    data = DisableInput(data=request.data)
    data.is_valid(raise_exception=True)
    user = request.user
    if not user.totp_enabled:
        raise serializers.ValidationError({"detail": "Two-step sign-in is not on."})
    if not user.check_password(data.validated_data["password"]):
        raise serializers.ValidationError({"password": "That is not your password."})
    if not _spend_code(user, data.validated_data["code"]):
        raise serializers.ValidationError({"code": "That code is not right, or was already used."})
    clear_mfa(user)
    audit.record(actor=user, action="access.mfa.disable", object_type="accounts.user", object_id=user.id, changes={})
    return Response(status=204)


def clear_mfa(user) -> None:
    user.totp_enabled, user.totp_secret, user.totp_last_counter = False, "", 0
    user.totp_recovery, user.totp_failures, user.totp_locked_until = [], 0, None
    user.save(
        update_fields=[
            "totp_enabled", "totp_secret", "totp_last_counter", "totp_recovery", "totp_failures", "totp_locked_until",
            "updated_at",
        ]
    )  # fmt: skip
