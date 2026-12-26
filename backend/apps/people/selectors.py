from django.db.models import Prefetch, Q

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
