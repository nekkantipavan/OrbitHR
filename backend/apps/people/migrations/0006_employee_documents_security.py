from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("people", "0005_employee_documents")]
    operations = [enable_tenant_rls("people_persondocument")]
