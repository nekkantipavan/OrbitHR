from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import PermissionByMethod
from apps.core import audit
from apps.people.selectors import get_visible_person, visible_people

from .models import Kind, Task, TemplateTask

# Starting rows for a company that has not written its own; they are ordinary editable templates afterwards.
STARTERS = {
    Kind.ONBOARDING: [
        "Collect identity and bank documents",
        "Sign appointment letter",
        "Create login and share access",
        "Issue equipment",
        "Add to attendance device",
        "Induction and safety briefing",
    ],
    Kind.OFFBOARDING: [
        "Accept resignation and confirm last working day",
        "Return equipment",
        "Clear dues with accounts",
        "Switch off login and device access",
        "Exit interview",
        "Final settlement",
    ],
}


def _kind(raw) -> str:
    if raw not in Kind.values:
        raise serializers.ValidationError({"kind": "Use onboarding or offboarding."})
    return raw


def _task_json(t: Task) -> dict:
    return {"id": str(t.id), "title": t.title, "done_on": t.done_on}


def _template_json(t: TemplateTask) -> dict:
    return {"id": str(t.id), "kind": t.kind, "title": t.title}


def _checklist(person, kind: str) -> dict:
    return {"kind": kind, "tasks": [_task_json(t) for t in Task.objects.filter(person=person, kind=kind)]}


class TemplateList(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "checklists.view", "POST": "checklists.manage"}

    def get(self, request):
        rows = TemplateTask.objects.all()
        if request.query_params.get("kind"):
            rows = rows.filter(kind=_kind(request.query_params["kind"]))
        return Response([_template_json(t) for t in rows])

    def post(self, request):
        kind = _kind(request.data.get("kind"))
        title = str(request.data.get("title", "")).strip()[:160]
        if not title:
            raise serializers.ValidationError({"title": "Give the task a title."})
        last = TemplateTask.objects.filter(kind=kind).count()
        t = TemplateTask.objects.create(kind=kind, title=title, position=last)
        return Response(_template_json(t), status=status.HTTP_201_CREATED)


class TemplateDetail(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"DELETE": "checklists.manage"}

    def delete(self, request, pk):
        get_object_or_404(TemplateTask, pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonChecklist(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "checklists.view", "POST": "checklists.manage"}

    def get(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        return Response(_checklist(person, _kind(request.query_params.get("kind", "onboarding"))))

    @transaction.atomic
    def post(self, request, person_id):
        person = get_visible_person(request.user, person_id)
        kind = _kind(request.data.get("kind"))
        if not Task.objects.filter(person=person, kind=kind).exists():
            if not TemplateTask.objects.filter(kind=kind).exists():
                for i, title in enumerate(STARTERS[Kind(kind)]):
                    TemplateTask.objects.create(kind=kind, title=title, position=i)
            for t in TemplateTask.objects.filter(kind=kind):
                Task.objects.create(person=person, kind=kind, title=t.title, position=t.position)
            audit.record(
                actor=request.user, action="checklists.start", object_type="people.person", object_id=person.id,
                changes={"kind": kind, "employee_code": person.employee_code},
            )  # fmt: skip
        return Response(_checklist(person, kind), status=status.HTTP_201_CREATED)


class Toggle(APIView):
    permission_classes = [PermissionByMethod]
    method_permissions = {"POST": "checklists.manage"}

    @transaction.atomic
    def post(self, request, pk):
        mine = visible_people(request.user).values("pk")
        task = get_object_or_404(Task, pk=pk, person_id__in=mine)
        if task.done_on:
            task.done_on, task.done_by_id = None, None
        else:
            task.done_on, task.done_by_id = timezone.localdate(), request.user.id
        task.save()
        return Response(_task_json(task))


class Desk(APIView):
    """Everyone with a started checklist and how far along they are."""

    permission_classes = [PermissionByMethod]
    method_permissions = {"GET": "checklists.view"}

    def get(self, request):
        kind = _kind(request.query_params.get("kind", "onboarding"))
        rows = (
            Task.objects.filter(kind=kind, person_id__in=visible_people(request.user).values("pk"))
            .values("person_id", "person__employee_code", "person__first_name", "person__last_name")
            .annotate(total=Count("id"), done=Count("id", filter=Q(done_on__isnull=False)))
            .order_by("person__employee_code")
        )
        return Response(
            [
                {
                    "person": {
                        "id": str(r["person_id"]),
                        "employee_code": r["person__employee_code"],
                        "name": f"{r['person__first_name']} {r['person__last_name']}".strip(),
                    },
                    "done": r["done"],
                    "total": r["total"],
                }
                for r in rows
            ]
        )
