from rest_framework.routers import DefaultRouter

from .api import AuditLogViewSet, RoleViewSet

router = DefaultRouter(trailing_slash=False)
router.register("roles", RoleViewSet, basename="role")
router.register("audit-log", AuditLogViewSet, basename="audit-log")
urlpatterns = router.urls
