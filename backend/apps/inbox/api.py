"""One list of everything waiting for this login to decide. It reads other apps and owns no data."""

from collections import Counter
from datetime import timedelta

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.accounts.scope import in_plants
from apps.accounts.services import permissions_for
from apps.attendance.models import Regularisation
from apps.comms.models import Announcement, DocumentRequest, TicketNote
from apps.core.audit import record
from apps.expenses.models import ExpenseClaim
from apps.leave.models import LeaveRequest
from apps.org.models import ApprovalPolicy
from apps.payroll.models import PayrollRun, Payslip
from apps.people.models import Employment, PersonDocument, Resignation
from apps.people.selectors import visible_people
from apps.talent.models import Opening

KINDS = ("leave", "attendance", "expense", "resignation", "document", "payroll")


def _kind_words(d) -> str:
    return d.get_kind_display().lower().replace("id card", "ID card")


class ApprovalPolicies(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "access.manage"}

    def get(self, request):
        days = dict(ApprovalPolicy.objects.values_list("kind", "sla_days"))
        return Response([{"kind": k, "sla_days": days.get(k)} for k in KINDS])


class ApprovalPolicyDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"PUT": "access.manage"}

    def put(self, request, kind):
        if kind not in KINDS:
            raise NotFound("Unknown kind of request.")
        field = serializers.IntegerField(min_value=1, max_value=60, allow_null=True)
        try:
            days = field.run_validation(request.data.get("sla_days"))
        except serializers.ValidationError:
            return Response(
                {"detail": "Give a whole number of days from 1 to 60, or leave it empty for no limit."}, status=400
            )
        if days is None:
            ApprovalPolicy.objects.filter(kind=kind).delete()
        else:
            ApprovalPolicy.objects.update_or_create(kind=kind, defaults={"sla_days": days})
        record(
            actor=request.user,
            action="approvals.policy.set",
            object_type="approval_policy",
            changes={"kind": kind, "sla_days": days},
        )
        return Response({"kind": kind, "sla_days": days})


class Approvals(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Only what this login may decide: the right permission, its plants, and nothing it raised itself."""
        user, may = request.user, permissions_for(request.user)
        people = visible_people(user).values("pk")
        items = []

        limits = dict(ApprovalPolicy.objects.values_list("kind", "sla_days"))
        now = timezone.now()

        def add(kind, obj, who, summary, link):
            since = getattr(obj, "created_at", None) or now
            age = max((now - since).days, 0)
            limit = limits.get(kind)
            items.append(
                {
                    "kind": kind,
                    "id": str(obj.id),
                    "who": who,
                    "summary": summary,
                    "link": link,
                    "waiting_days": age,
                    "overdue": limit is not None and age >= limit,
                }
            )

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
        if "people.sensitive.manage" in may:
            unchecked = PersonDocument.objects.filter(review_status="pending", person_id__in=people)
            for r in unchecked.select_related("person").order_by("created_at")[:100]:
                add("document", r, who(r.person), f"{r.title} to check", f"/people/{r.person_id}")
        if "payroll.approve" in may:
            runs = in_plants(PayrollRun.objects.filter(status="draft", generated_at__isnull=False), user)
            for run in runs.exclude(created_by_id=user.id).exclude(generated_by_id=user.id).select_related("plant"):
                add("payroll", run, run.plant.name, f"Payroll {run.month:02d}/{run.year}", f"/payroll/{run.id}")
        items.sort(key=lambda i: (not i["overdue"], -i["waiting_days"]))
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

        def tenure(person):
            if not person.joined_on:
                return "Not recorded"
            years = (on - person.joined_on).days / 365.25
            return "Under 1 year" if years < 1 else "1 to 5 years" if years < 5 else "5 years or more"

        order = ["Under 1 year", "1 to 5 years", "5 years or more", "Not recorded"]
        lengths = Counter(tenure(j.person) for j in jobs)

        month, months = on.replace(day=1), []
        for _ in range(6):
            months.append(month)
            month = (month - timedelta(days=1)).replace(day=1)
        monthly = [
            {
                "month": f"{m:%Y-%m}",
                "joined": people.filter(joined_on__year=m.year, joined_on__month=m.month, joined_on__lte=on).count(),
                "left": people.filter(exited_on__year=m.year, exited_on__month=m.month, exited_on__lte=on).count(),
            }
            for m in reversed(months)
        ]

        open_positions = None  # only for logins that may see hiring
        if "hiring.view" in permissions_for(request.user):
            openings = in_plants(Opening.objects.filter(status=Opening.Status.OPEN), request.user)
            open_positions = openings.aggregate(t=Sum("positions"))["t"] or 0

        return Response(
            {
                "on": on,
                "by_gender": counted(j.person.gender or "Not recorded" for j in jobs),
                "by_tenure": [{"name": n, "count": lengths[n]} for n in order if lengths[n]],
                "monthly": monthly,
                "open_positions": open_positions,
                "headcount": len(jobs),
                "by_plant": counted(j.plant.name for j in jobs),
                "by_department": counted(j.org_unit.name if j.org_unit else "No department" for j in jobs),
                "by_type": counted(j.person.workforce_type for j in jobs),
                "joined_last_year": people.filter(joined_on__gt=year_before, joined_on__lte=on).count(),
                "left_last_year": people.filter(exited_on__gt=year_before, exited_on__lte=on).count(),
            }
        )


UPDATES_DAYS = 30


def _own_login_person(user):
    if not user.person_id:
        raise NotFound("This login is not linked to an employee.")
    return user.person_id


class MyUpdates(APIView):
    """What happened to the signed-in employee's own things in the last 30 days. Reads other apps, owns nothing."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user, person_id = request.user, _own_login_person(request.user)
        since = timezone.now() - timedelta(days=UPDATES_DAYS)
        items = []

        def add(kind, at, text, link):
            items.append({"kind": kind, "at": at, "text": text, "link": link})

        for r in LeaveRequest.objects.filter(
            person_id=person_id, status__in=["approved", "rejected"], decided_at__gte=since
        ).select_related("leave_type"):
            add(
                "leave",
                r.decided_at,
                f"Your {r.leave_type.name} leave from {r.start_date} was {r.status}.",
                "/my-leave",
            )
        for c in ExpenseClaim.objects.filter(
            person_id=person_id, status__in=["approved", "rejected", "paid"], decided_at__gte=since
        ):
            add("expense", c.decided_at, f"Your {c.category} claim of {c.amount} was {c.status}.", "/expenses")
        for n in (
            TicketNote.objects.filter(ticket__person_id=person_id, internal=False, created_at__gte=since)
            .exclude(author_id=user.id)
            .select_related("ticket")
        ):
            add("ticket", n.created_at, f'HR replied to "{n.ticket.subject}".', "/help")
        for s in Payslip.objects.filter(
            person_id=person_id, run__status=PayrollRun.Status.APPROVED, created_at__gte=since
        ).select_related("run"):
            add("payslip", s.created_at, f"Your payslip for {s.run.month:02d}/{s.run.year} is ready.", "/my-payslips")
        for d in DocumentRequest.objects.filter(
            person_id=person_id, status__in=["ready", "declined"], handled_at__gte=since
        ):
            word = "is ready" if d.status == "ready" else "was declined"
            add("document", d.handled_at, f"Your {_kind_words(d)} request {word}.", "/document-requests")
        job = Employment.objects.filter(person_id=person_id, valid_to__isnull=True).first()
        today = timezone.localdate()
        for a in (
            Announcement.objects.filter(created_at__gte=since)
            .filter(
                Q(starts_on__isnull=True) | Q(starts_on__lte=today), Q(ends_on__isnull=True) | Q(ends_on__gte=today)
            )
            .filter(Q(plant__isnull=True) | Q(plant_id=job.plant_id if job else None))
        ):
            add("notice", a.created_at, a.title, "/announcements")
        items.sort(key=lambda i: i["at"], reverse=True)
        seen = user.updates_seen_at
        unread = sum(1 for i in items if seen is None or i["at"] > seen)
        return Response({"unread": unread, "items": items[:50]})


class MyUpdatesSeen(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _own_login_person(request.user)
        request.user.updates_seen_at = timezone.now()
        request.user.save(update_fields=["updates_seen_at"])
        return Response(status=204)
