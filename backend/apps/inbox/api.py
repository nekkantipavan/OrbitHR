"""One list of everything waiting for this login to decide. It reads other apps and owns no data."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.scope import in_plants
from apps.accounts.services import permissions_for
from apps.attendance.models import Regularisation
from apps.expenses.models import ExpenseClaim
from apps.leave.models import LeaveRequest
from apps.payroll.models import PayrollRun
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
        if "payroll.approve" in may:
            runs = in_plants(PayrollRun.objects.filter(status="draft", generated_at__isnull=False), user)
            for run in runs.exclude(created_by_id=user.id).exclude(generated_by_id=user.id).select_related("plant"):
                add("payroll", run, run.plant.name, f"Payroll {run.month:02d}/{run.year}", f"/payroll/{run.id}")
        return Response({"count": len(items), "items": items})
