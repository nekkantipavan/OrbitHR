from rest_framework.routers import DefaultRouter

from . import api

router = DefaultRouter(trailing_slash=False)
router.register("shifts", api.ShiftViewSet, basename="shift")
router.register("rotation-patterns", api.PatternViewSet, basename="rotation-pattern")

urlpatterns = router.urls
