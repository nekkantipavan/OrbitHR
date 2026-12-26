"""Checks for logins limited to some plants. Another plant's records look like they do not exist (404)."""

from rest_framework.exceptions import NotFound, PermissionDenied

from .services import plant_scope


def require_company_wide(user) -> None:
    if plant_scope(user) is not None:
        raise PermissionDenied("This setting applies to every plant, and your login is limited to some plants.")


def require_plant(user, plant_id) -> None:
    scope = plant_scope(user)
    if scope is not None and plant_id not in scope:
        raise NotFound()


def in_plants(queryset, user, field: str = "plant_id"):
    scope = plant_scope(user)
    return queryset if scope is None else queryset.filter(**{f"{field}__in": scope})
