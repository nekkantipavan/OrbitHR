from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts import services as access
from apps.accounts.models import User
from apps.core.models import Tenant
from common.tenancy import tenant_context


class Command(BaseCommand):
    help = "Give a user a role (or take it away with --revoke). Use until the user administration screens exist."

    def add_arguments(self, parser):
        parser.add_argument("tenant", help="Company code")
        parser.add_argument("username")
        parser.add_argument("role", help="Role code, for example hr_admin or viewer")
        parser.add_argument("--revoke", action="store_true", help="Remove the role instead of giving it")

    def handle(self, *args, tenant, username, role, revoke, **options):
        company = Tenant.objects.filter(code=tenant.strip().lower()).first()
        if company is None:
            raise CommandError(f"No company with code '{tenant}'.")
        with transaction.atomic(), tenant_context(company.id):
            access.ensure_system_roles()
            user = User.objects.filter(username=username).first()
            if user is None:
                raise CommandError(f"No user '{username}' in '{company.code}'.")
            try:
                (access.revoke_role if revoke else access.grant_role)(user, role)
            except access.AccessError as error:
                raise CommandError(str(error)) from error
        verb = "Removed" if revoke else "Granted"
        self.stdout.write(self.style.SUCCESS(f"{verb} role '{role}' for '{username}' in '{company.code}'."))
