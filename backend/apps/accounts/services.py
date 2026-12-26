from django.db import transaction

from apps.core import audit

from .catalog import PERMISSIONS, SYSTEM_ROLES
from .models import Role, RolePermission, UserRole


class AccessError(ValueError):
    pass


@transaction.atomic
def set_role_permissions(role: Role, permissions) -> None:
    unknown = set(permissions) - set(PERMISSIONS)
    if unknown:
        raise AccessError(f"Unknown permission: {', '.join(sorted(unknown))}")
    role.grants.exclude(permission__in=permissions).delete()
    for permission in permissions:
        RolePermission.objects.get_or_create(role=role, permission=permission, defaults={"tenant_id": role.tenant_id})


@transaction.atomic
def ensure_system_roles() -> None:
    """Create or refresh the built-in roles for the current company. Safe to repeat."""
    for code, (name, permissions) in SYSTEM_ROLES.items():
        role, _ = Role.objects.update_or_create(code=code, defaults={"name": name, "is_system": True})
        set_role_permissions(role, permissions)


def permissions_of_role(code: str) -> set[str]:
    return set(RolePermission.objects.filter(role__code=code).values_list("permission", flat=True))


def permissions_for(user) -> set[str]:
    """Everything `user` may do. Cached on the user object for the length of a request."""
    if not getattr(user, "is_authenticated", False):
        return set()
    if not hasattr(user, "_permission_cache"):
        user._permission_cache = set(
            RolePermission.objects.filter(role__user_links__user=user).values_list("permission", flat=True)
        )
    return user._permission_cache


def _role(code: str) -> Role:
    try:
        return Role.objects.get(code=code)
    except Role.DoesNotExist:
        raise AccessError(f"No role called '{code}'.") from None


@transaction.atomic
def grant_role(user, code: str, *, actor=None) -> None:
    role = _role(code)
    _, created = UserRole.objects.get_or_create(user=user, role=role, defaults={"tenant_id": user.tenant_id})
    if created:
        audit.record(
            actor=actor,
            action="access.role.grant",
            object_type="accounts.user",
            object_id=user.id,
            changes={"user": user.username, "role": code},
        )


@transaction.atomic
def revoke_role(user, code: str, *, actor=None) -> None:
    deleted, _ = UserRole.objects.filter(user=user, role__code=code).delete()
    if deleted:
        audit.record(
            actor=actor,
            action="access.role.revoke",
            object_type="accounts.user",
            object_id=user.id,
            changes={"user": user.username, "role": code},
        )
