from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter(trailing_slash=False)
router.register("people", views.PersonViewSet, basename="person")

urlpatterns = router.urls
