from django.db import migrations

from common.rls import enable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [("attendance", "0001_initial")]
    operations = [
        enable_tenant_rls(t)
        for t in (
            "attendance_attendancepolicy",
            "attendance_device",
            "attendance_badge",
            "attendance_punch",
            "attendance_attendanceday",
            "attendance_regularisation",
        )
    ]
