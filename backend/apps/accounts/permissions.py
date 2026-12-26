from rest_framework.permissions import BasePermission

from .services import permissions_for


class PermissionByAction(BasePermission):
    """Lets a viewset name the permission each action needs.

        permission_classes = [PermissionByAction]
        permission_map = {"list": "people.view", "create": "people.manage"}

    An action that is not listed is refused, so a new endpoint is closed until someone opens it.
    """

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        needed = getattr(view, "permission_map", {}).get(getattr(view, "action", None))
        return needed is not None and needed in permissions_for(request.user)
