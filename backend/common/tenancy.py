"""Per-transaction tenant scoping, enforced by PostgreSQL row-level security.

The tenant id lives in the transaction-local setting `app.tenant_id`. Every tenant table
has a policy comparing its `tenant_id` column with that setting, so a query can only ever
see or write rows of the current tenant, even if application code forgets a filter.
"""

import uuid
from contextlib import contextmanager

from django.db import connection, transaction

SETTING = "app.tenant_id"
# SQL expression used by the row-level-security policies.
POLICY_EXPR = f"nullif(current_setting('{SETTING}', true), '')::uuid"


def set_current_tenant(tenant_id) -> None:
    """Scope the open transaction to `tenant_id` (or to no tenant when None).

    The setting is transaction-local, so it needs an open transaction and cannot leak to
    the next request that reuses the connection.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("set_current_tenant needs an open transaction.")
    value = str(tenant_id) if tenant_id else ""
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config(%s, %s, true)", [SETTING, value])


def get_current_tenant_id() -> uuid.UUID | None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nullif(current_setting(%s, true), '')", [SETTING])
        value = cursor.fetchone()[0]
    return uuid.UUID(value) if value else None


@contextmanager
def tenant_context(tenant_id):
    """Run a block (a Celery task, a management command) as one tenant."""
    with transaction.atomic():
        previous = get_current_tenant_id()
        set_current_tenant(tenant_id)
        yield
        # Only reached on success; on an exception the rollback reverts the setting.
        set_current_tenant(previous)
