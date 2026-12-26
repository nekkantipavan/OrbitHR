from django.urls import path
from rest_framework.routers import DefaultRouter

from .api import AuditLogViewSet, PermissionList, RoleViewSet, UserViewSet

router = DefaultRouter(trailing_slash=False)
router.register("roles", RoleViewSet, basename="role")
router.register("users", UserViewSet, basename="user")
router.register("audit-log", AuditLogViewSet, basename="audit-log")
urlpatterns = [path("permissions", PermissionList.as_view()), *router.urls]
