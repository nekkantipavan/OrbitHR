from django.urls import path

from . import api

urlpatterns = [
    path("approvals", api.Approvals.as_view()),
    path("approval-policies", api.ApprovalPolicies.as_view()),
    path("approval-policies/<str:kind>", api.ApprovalPolicyDetail.as_view()),
    path("analytics", api.Analytics.as_view()),
    path("me/updates", api.MyUpdates.as_view()),
    path("me/updates/seen", api.MyUpdatesSeen.as_view()),
]
