from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api

router = SimpleRouter(trailing_slash=False)
router.register("devices", api.DeviceViewSet, basename="device")

urlpatterns = [
    path("attendance", api.DailyView.as_view()),
    path("attendance/process", api.ProcessView.as_view()),
    path("attendance/overtime", api.OvertimeView.as_view()),
    path("attendance/report", api.ReportView.as_view()),
    path("attendance/enrolment", api.EnrolmentView.as_view()),
    path("attendance/compliance", api.ComplianceView.as_view()),
    path("attendance/comp-off", api.CompOffView.as_view()),
    path("attendance/roster-rest", api.RosterRestView.as_view()),
    path("attendance/muster", api.MusterView.as_view()),
    path("plants/<uuid:pk>/geofence", api.PlantGeofence.as_view()),
    path("me/check-in", api.MyCheckIn.as_view()),
    path("attendance/policy", api.PolicyView.as_view()),
    path("attendance/unmatched-punches", api.UnmatchedPunchView.as_view()),
    path("people/<uuid:person_id>/attendance", api.PersonAttendanceView.as_view()),
    path("people/<uuid:person_id>/badges", api.BadgeList.as_view()),
    path("badges/<uuid:pk>/deactivate", api.BadgeDeactivate.as_view()),
    path("regularisations", api.RegularisationListCreate.as_view()),
    path("regularisations/bulk", api.RegularisationBulk.as_view()),
    path("regularisations/<uuid:pk>/decide", api.RegularisationDecide.as_view()),
    *router.urls,
]
