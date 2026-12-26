from django.apps import AppConfig


class AttendanceConfig(AppConfig):
    name = "apps.attendance"
    label = "attendance"

    def ready(self):
        from . import signals  # noqa: F401  (connects the leave and holiday listeners)
