from django.urls import path

from . import api

urlpatterns = [
    path("checklist-templates", api.TemplateList.as_view()),
    path("checklist-templates/<uuid:pk>", api.TemplateDetail.as_view()),
    path("checklists", api.Desk.as_view()),
    path("people/<uuid:person_id>/checklist", api.PersonChecklist.as_view()),
    path("checklist-tasks/<uuid:pk>/toggle", api.Toggle.as_view()),
]
