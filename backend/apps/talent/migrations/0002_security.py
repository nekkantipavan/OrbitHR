from django.db import migrations

from common.rls import enable_tenant_rls

TABLES = (
    "talent_opening",
    "talent_candidate",
    "talent_trainingsession",
    "talent_trainingattendance",
    "talent_appraisalcycle",
    "talent_appraisalreview",
    "talent_lettertemplate",
    "talent_poshcomplaint",
)


class Migration(migrations.Migration):
    dependencies = [("talent", "0001_records")]
    operations = [enable_tenant_rls(t) for t in TABLES]
