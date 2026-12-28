from django.urls import path
from rest_framework.routers import DefaultRouter

from . import login_link, record_views, resignation, views

router = DefaultRouter(trailing_slash=False)
router.register("people", views.PersonViewSet, basename="person")

urlpatterns = [
    path("me/resignation", resignation.MyResignation.as_view()),
    path("me/resignation/withdraw", resignation.MyResignationWithdraw.as_view()),
    path("resignations", resignation.ResignationList.as_view()),
    path("resignations/<uuid:pk>/decide", resignation.ResignationDecide.as_view()),
    path("org-chart", views.OrgChart.as_view()),
    path("people/<uuid:person_id>/login", login_link.PersonLogin.as_view()),
    path("people/<uuid:person_id>/contacts", record_views.ContactList.as_view()),
    path("people/<uuid:person_id>/contacts/<uuid:pk>", record_views.ContactDetail.as_view()),
    path("people/<uuid:person_id>/statutory", record_views.StatutoryDetail.as_view()),
    path("people/<uuid:person_id>/bank-accounts", record_views.BankAccountList.as_view()),
    path("people/<uuid:person_id>/photo", record_views.PersonPhoto.as_view()),
    path("people/<uuid:person_id>/documents", record_views.DocumentList.as_view()),
    path("people/<uuid:person_id>/documents/<uuid:pk>", record_views.DocumentDetail.as_view()),
    path("people/<uuid:person_id>/documents/<uuid:pk>/review", record_views.DocumentReview.as_view()),
    path("people/<uuid:person_id>/documents/<uuid:pk>/download", record_views.DocumentDownload.as_view()),
    *router.urls,
]
