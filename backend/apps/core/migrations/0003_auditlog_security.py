from django.db import migrations

from common.rls import enable_tenant_rls

APPEND_ONLY = """
CREATE FUNCTION core_auditlog_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'The audit log is append-only.';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER core_auditlog_no_change
    BEFORE UPDATE OR DELETE ON core_auditlog
    FOR EACH ROW EXECUTE FUNCTION core_auditlog_append_only();
"""

UNDO = """
DROP TRIGGER core_auditlog_no_change ON core_auditlog;
DROP FUNCTION core_auditlog_append_only();
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0002_auditlog")]
    operations = [enable_tenant_rls("core_auditlog"), migrations.RunSQL(APPEND_ONLY, UNDO)]
