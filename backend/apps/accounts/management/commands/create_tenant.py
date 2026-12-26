import getpass
from io import StringIO

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts import services as access
from apps.accounts.models import User
from apps.core.models import Tenant
from common.tenancy import tenant_context


class Command(BaseCommand):
    help = "Create a company (tenant) and its first administrator login."

    def add_arguments(self, parser):
        parser.add_argument("code", help="Short name typed at login, e.g. acme")
        parser.add_argument("name", help="Company name")
        parser.add_argument("--admin", default="admin", help="Administrator username")
        parser.add_argument("--password", help="Administrator password (prompted if omitted)")

    def handle(self, *args, code, name, admin, password, **options):
        code = code.strip().lower()
        if Tenant.objects.filter(code=code).exists():
            raise CommandError(f"Tenant '{code}' already exists.")
        password = password or getpass.getpass("Administrator password: ")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError("Weak password: " + " ".join(error.messages)) from error
        with transaction.atomic():
            tenant = Tenant.objects.create(code=code, name=name)
            with tenant_context(tenant.id):
                user = User.objects.create_user(tenant, admin, password)
                access.ensure_system_roles()
                access.grant_role(user, "hr_admin")
        # by name, not by import: shifts sit above accounts in the layer order
        call_command("seed_shifts", code, stdout=StringIO())
        self.stdout.write(self.style.SUCCESS(f"Created tenant '{code}' with administrator '{admin}'."))
