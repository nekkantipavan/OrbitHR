from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("people", "0003_employee_record")]
    operations = [
        enable_tenant_rls(table) for table in ("people_personcontact", "people_personstatutory", "people_personbankaccount")
    ]
