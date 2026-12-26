from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts import services as access
from apps.core.models import Tenant
from common.tenancy import tenant_context


class Command(BaseCommand):
    help = (
        "Update every company's built-in roles to match the permission catalogue. Run after a release adds permissions."
    )

    def handle(self, *args, **options):
        count = 0
        for tenant in Tenant.objects.all():
            with transaction.atomic(), tenant_context(tenant.id):
                access.ensure_system_roles()
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Updated built-in roles for {count} companies."))
