from django.core.management.base import BaseCommand

from apps.core.models import Tenant
from apps.shifts import services
from common.tenancy import tenant_context


class Command(BaseCommand):
    help = "Give every company that has no shifts yet the starting set (SS, MS, GS and a weekly SS/MS swap)."

    def add_arguments(self, parser):
        parser.add_argument("company", nargs="?", help="Company code; every company if left out")

    def handle(self, *args, company=None, **options):
        for tenant in Tenant.objects.filter(**({"code": company} if company else {})):
            with tenant_context(tenant.id):
                services.ensure_default_shifts()
        self.stdout.write(self.style.SUCCESS("Starting shifts are in place."))
