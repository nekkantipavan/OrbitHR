from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from apps.attendance import services
from apps.core.models import Tenant
from common.tenancy import tenant_context


class Command(BaseCommand):
    help = "Work out attendance for a day (default: yesterday) for everyone employed that day. Safe to repeat."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="YYYY-MM-DD; default is yesterday")
        parser.add_argument("--company", help="Company code; every company if left out")

    def handle(self, *args, date=None, company=None, **options):
        try:
            day = _parse(date)
        except ValueError as exc:
            raise CommandError("--date must look like 2025-01-06") from exc
        tenants = Tenant.objects.filter(**({"code": company} if company else {}))
        if company and not tenants.exists():
            raise CommandError(f"No company with code {company!r}")
        for tenant in tenants:
            with tenant_context(tenant.id):
                count = services.process_date(day)
            self.stdout.write(f"{tenant.code}: {count} people for {day}")


def _parse(value):
    if value is None:
        return date.today() - timedelta(days=1)
    return date.fromisoformat(value)
