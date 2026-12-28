from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=False)
router.register("plants", views.PlantViewSet, basename="plant")
router.register("org-units", views.OrgUnitViewSet, basename="orgunit")
router.register("designations", views.DesignationViewSet, basename="designation")

urlpatterns = [
    path("users/<uuid:pk>/plants", views.UserPlants.as_view()),
    path("users/<uuid:pk>/departments", views.UserDepartments.as_view()),
    *router.urls,
]
