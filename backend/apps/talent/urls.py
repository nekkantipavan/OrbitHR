from django.urls import path
from rest_framework.routers import SimpleRouter

from . import api

router = SimpleRouter(trailing_slash=False)
for prefix, view in (
    ("openings", api.OpeningViewSet),
    ("candidates", api.CandidateViewSet),
    ("training-sessions", api.TrainingSessionViewSet),
    ("training-attendance", api.TrainingAttendanceViewSet),
    ("appraisal-cycles", api.AppraisalCycleViewSet),
    ("appraisal-reviews", api.AppraisalReviewViewSet),
    ("letter-templates", api.LetterTemplateViewSet),
    ("posh-complaints", api.PoshComplaintViewSet),
):
    router.register(prefix, view, basename=prefix)

urlpatterns = [
    path("me/appraisals", api.MyAppraisals.as_view()),
    path("me/appraisals/<uuid:cycle_id>", api.MyAppraisals.as_view()),
    path("training-attendance/<uuid:pk>/certificate", api.TrainingCertificate.as_view()),
    path("people/<uuid:person_id>/letters/<uuid:pk>", api.Letter.as_view()),
    path("people/<uuid:person_id>/letters/<uuid:pk>.pdf", api.LetterPdf.as_view()),
    *router.urls,
]
