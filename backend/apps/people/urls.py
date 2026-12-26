from django.urls import path
from rest_framework.routers import DefaultRouter

from . import record_views, views

router = DefaultRouter(trailing_slash=False)
router.register("people", views.PersonViewSet, basename="person")

urlpatterns = [
    path("people/<uuid:person_id>/contacts", record_views.ContactList.as_view()),
    path("people/<uuid:person_id>/contacts/<uuid:pk>", record_views.ContactDetail.as_view()),
    path("people/<uuid:person_id>/statutory", record_views.StatutoryDetail.as_view()),
    path("people/<uuid:person_id>/bank-accounts", record_views.BankAccountList.as_view()),
    *router.urls,
]
