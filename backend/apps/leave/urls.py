from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api

router = SimpleRouter(trailing_slash=False)
router.register("leave-types", api.LeaveTypeViewSet, basename="leave-type")
router.register("holidays", api.HolidayViewSet, basename="holiday")

urlpatterns = [
    path("me/leave", api.MyLeave.as_view()),
    path("leave-rollover", api.Rollover.as_view()),
    path("leave-requests", api.RequestList.as_view()),
    path("leave-requests/preview", api.Preview.as_view()),
    path("leave-requests/<uuid:pk>/decide", api.RequestDecide.as_view()),
    path("leave-requests/<uuid:pk>/pdf", api.RequestPdf.as_view()),
    path("leave-requests/<uuid:pk>/cancel", api.RequestCancel.as_view()),
    path("people/<uuid:person_id>/leave-balances", api.Balances.as_view()),
    *router.urls,
]
