from django.http import JsonResponse
from django.urls import include, path


def healthz(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("healthz", healthz),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.accounts.api_urls")),
    path("api/v1/", include("apps.org.urls")),
    path("api/v1/", include("apps.shifts.urls")),
    path("api/v1/", include("apps.people.urls")),
    path("api/v1/", include("apps.rostering.urls")),
    path("api/v1/", include("apps.leave.urls")),
    path("api/v1/", include("apps.payroll.urls")),
    path("api/v1/", include("apps.attendance.urls")),
    path("api/v1/", include("apps.expenses.urls")),
    path("api/v1/", include("apps.assets.urls")),
    path("api/v1/", include("apps.checklists.urls")),
    path("api/v1/", include("apps.comms.urls")),
    path("api/v1/", include("apps.inbox.urls")),
    path("api/v1/", include("apps.talent.urls")),
]
