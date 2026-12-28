from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("comms", "0003_document_request")]
    operations = [enable_tenant_rls("comms_documentrequest")]
