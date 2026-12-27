"""One list of everything waiting for this login to decide. It reads other apps and owns no data."""

from collections import Counter
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.accounts.scope import in_plants
from apps.accounts.services import permissions_for
from apps.attendance.models import Regularisation
from apps.expenses.models import ExpenseClaim
from apps.leave.models import LeaveRequest
from apps.payroll.models import PayrollRun
from apps.people.models import Employment, Resignation
from apps.people.selectors import visible_people


class Approvals(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Only what this login may decide: the right permission, its plants, and nothing it raised itself."""
        user, may = request.user, permissions_for(request.user)
        people = visible_people(user).values("pk")
        items = []

        def add(kind, obj, who, summary, link):
            items.append({"kind": kind, "id": str(obj.id), "who": who, "summary": summary, "link": link})

        def waiting(model):
            rows = model.objects.filter(status="pending", person_id__in=people).exclude(requested_by_id=user.id)
            return rows.select_related("person").order_by("created_at")[:100]

        def who(person):
            return f"{person.employee_code} {person.full_name}"

        if "leave.approve" in may:
            for r in waiting(LeaveRequest):
                add("leave", r, who(r.person), f"Leave {r.start_date} to {r.end_date}", "/leave")
        if "attendance.approve" in may:
            for r in waiting(Regularisation):
                add("attendance", r, who(r.person), f"Attendance correction for {r.date}", "/attendance/corrections")
        if "expenses.approve" in may:
            for r in waiting(ExpenseClaim):
                add("expense", r, who(r.person), f"{r.category}, Rs. {r.amount}", "/expenses")
        if "people.manage" in may:
            for r in waiting(Resignation):
                add("resignation", r, who(r.person), f"Resignation, last day {r.last_working_day}", "/resignations")
        if "payroll.approve" in may:
            runs = in_plants(PayrollRun.objects.filter(status="draft", generated_at__isnull=False), user)
            for run in runs.exclude(created_by_id=user.id).exclude(generated_by_id=user.id).select_related("plant"):
                add("payroll", run, run.plant.name, f"Payroll {run.month:02d}/{run.year}", f"/payroll/{run.id}")
        return Response({"count": len(items), "items": items})


class Analytics(APIView):
    """Headcount today (or `on`) and movement in the year before, for the plants this login may see."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "people.view"}

    def get(self, request):
        raw = request.query_params.get("on")
        try:
            on = serializers.DateField().run_validation(raw) if raw else timezone.localdate()
        except serializers.ValidationError:
            return Response({"detail": "Give the date as YYYY-MM-DD."}, status=400)
        current = Employment.objects.filter(valid_from__lte=on).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=on))
        jobs = in_plants(current, request.user).select_related("plant", "org_unit", "person")
        year_before = on - timedelta(days=365)
        people = visible_people(request.user)

        def counted(names):
            return [{"name": n, "count": c} for n, c in sorted(Counter(names).items())]

        return Response(
            {
                "on": on,
                "headcount": len(jobs),
                "by_plant": counted(j.plant.name for j in jobs),
                "by_department": counted(j.org_unit.name if j.org_unit else "No department" for j in jobs),
                "by_type": counted(j.person.workforce_type for j in jobs),
                "joined_last_year": people.filter(joined_on__gt=year_before, joined_on__lte=on).count(),
                "left_last_year": people.filter(exited_on__gt=year_before, exited_on__lte=on).count(),
            }
        )
