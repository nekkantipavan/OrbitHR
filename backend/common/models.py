from django.db import models

from .tenancy import get_current_tenant_id
from .uuid7 import uuid7


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantModel(BaseModel):
    """Base for every table that belongs to one company.

    Each concrete table needs `enable_tenant_rls(<table>)` in a migration; the test
    `test_every_tenant_table_has_row_level_security` fails the build if one is missed.
    """

    tenant = models.ForeignKey("core.Tenant", on_delete=models.PROTECT, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.tenant_id is None:
            self.tenant_id = get_current_tenant_id()
            if self.tenant_id is None:
                raise RuntimeError("No tenant is set. Use tenant_context() or log in first.")
        super().save(*args, **kwargs)
