from django.db.models import OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.accounts.services import plant_scope

from .models import Employment, Person


def people_with_current_job(search: str = ""):
    """People plus their open employment period, fetched in two queries."""
    open_jobs = Employment.objects.filter(valid_to__isnull=True).select_related(
        "designation", "plant", "org_unit", "shift", "rotation_pattern"
    )
    queryset = Person.objects.prefetch_related(Prefetch("employments", queryset=open_jobs, to_attr="open_jobs"))
    search = search.strip()
    if search:
        queryset = queryset.filter(
            Q(first_name__icontains=search) | Q(last_name__icontains=search) | Q(employee_code__icontains=search)
        )
    return queryset.order_by("employee_code")


def visible_people(user, queryset=None):
    """The people `user` may see. For a login limited to plants: those whose job today is at one of them
    (else their last job, else their first coming one). Someone with no job belongs to no plant."""
    queryset = Person.objects.all() if queryset is None else queryset
    scope = plant_scope(user)
    if scope is None:
        return queryset
    today = timezone.localdate()
    jobs = Employment.objects.filter(person=OuterRef("pk"))
    started = jobs.filter(valid_from__lte=today).order_by("-valid_from").values("plant_id")[:1]
    coming = jobs.filter(valid_from__gt=today).order_by("valid_from").values("plant_id")[:1]
    return queryset.annotate(scope_plant=Coalesce(Subquery(started), Subquery(coming))).filter(scope_plant__in=scope)


def get_visible_person(user, pk):
    return get_object_or_404(visible_people(user), pk=pk)
