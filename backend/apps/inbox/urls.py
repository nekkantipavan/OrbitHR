from django.urls import path

from . import api

urlpatterns = [path("approvals", api.Approvals.as_view()), path("analytics", api.Analytics.as_view())]
