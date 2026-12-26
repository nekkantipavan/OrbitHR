from django.urls import path

from . import api

urlpatterns = [
    path("roster", api.RosterView.as_view()),
    path("roster/overrides", api.OverrideView.as_view()),
]
