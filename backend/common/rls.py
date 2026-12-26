"""Migration helper that puts a table under tenant row-level security."""

from django.db import migrations

from .tenancy import POLICY_EXPR


def enable_tenant_rls(table: str) -> migrations.RunSQL:
    """Add to the migration that creates (or follows) a table with a `tenant_id` column.

    FORCE makes the policy apply to the table owner too, so the migration role cannot
    silently read across tenants either. Only superusers and roles with BYPASSRLS are
    exempt, which is why the runtime role must be neither.
    """
    return migrations.RunSQL(
        sql=[
            f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY',
            f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY',
            f'CREATE POLICY tenant_isolation ON "{table}" '
            f"USING (tenant_id = {POLICY_EXPR}) WITH CHECK (tenant_id = {POLICY_EXPR})",
        ],
        reverse_sql=[
            f'DROP POLICY tenant_isolation ON "{table}"',
            f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY',
            f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY',
        ],
    )
