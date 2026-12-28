from django.db import transaction

from apps.core import audit

from .catalog import PERMISSIONS, SYSTEM_ROLES
from .models import Role, RolePermission, User, UserDepartment, UserPlant, UserRole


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


# these reach every plant, so a login limited to some plants never holds them
COMPANY_WIDE = {"access.manage", "audit.view", "shifts.manage", "posh.manage"}


def plant_scope(user) -> frozenset | None:
    """The plants `user` is limited to, or None for every plant. Cached like the permissions."""
    if not hasattr(user, "_plant_cache"):
        ids = frozenset(UserPlant.objects.filter(user=user).values_list("plant_id", flat=True))
        user._plant_cache = ids or None
    return user._plant_cache


def department_scope(user) -> frozenset | None:
    """The org units `user` is limited to (before adding their children), or None for every department."""
    if not hasattr(user, "_department_cache"):
        ids = frozenset(UserDepartment.objects.filter(user=user).values_list("org_unit_id", flat=True))
        user._department_cache = ids or None
    return user._department_cache


def ensure_an_administrator_remains() -> None:
    """Call inside the change's transaction: raises (so the change is undone) if nobody is left who can
    manage users for the whole company."""
    admins = User.objects.filter(
        is_active=True,
        role_links__role__grants__permission="access.manage",
        plant_links__isnull=True,
        department_links__isnull=True,
    )
    if not admins.exists():
        raise AccessError("That would leave nobody able to manage users and roles.")


def permissions_for(user) -> set[str]:
    """Everything `user` may do. Cached on the user object for the length of a request."""
    if not getattr(user, "is_authenticated", False):
        return set()
    if not hasattr(user, "_permission_cache"):
        user._permission_cache = set(
            RolePermission.objects.filter(role__user_links__user=user).values_list("permission", flat=True)
        )
        if plant_scope(user) is not None:
            user._permission_cache -= COMPANY_WIDE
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
