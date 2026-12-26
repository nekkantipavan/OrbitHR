from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.models import Tenant
from common.fields import EncryptedCharField
from common.tenancy import tenant_context


def encrypted_fields():
    for model in apps.get_models():
        names = [f.name for f in model._meta.get_fields() if isinstance(f, EncryptedCharField)]
        if names and hasattr(model, "tenant_id"):
            yield model, names


class Command(BaseCommand):
    help = (
        "Re-encrypt every sensitive column with the newest key in ORBIT_FIELD_KEYS (and encrypt any value saved "
        "before encryption existed). Run after adding a new key at the front of the list, before removing the old one."
    )

    def handle(self, *args, **options):
        rows = 0
        for tenant in Tenant.objects.all():
            with transaction.atomic(), tenant_context(tenant.id):
                for model, names in encrypted_fields():
                    for obj in model.objects.all():
                        # update() writes through the field, which encrypts with the newest key
                        model.objects.filter(pk=obj.pk).update(**{n: getattr(obj, n) for n in names})
                        rows += 1
        self.stdout.write(self.style.SUCCESS(f"Re-encrypted {rows} rows."))
