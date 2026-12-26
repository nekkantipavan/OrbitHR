from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=False)
router.register("plants", views.PlantViewSet, basename="plant")
router.register("org-units", views.OrgUnitViewSet, basename="orgunit")
router.register("designations", views.DesignationViewSet, basename="designation")

urlpatterns = router.urls
