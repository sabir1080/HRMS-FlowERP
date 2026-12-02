from django.apps import AppConfig


class ReportsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "reports"
    verbose_name = "Reports"

    def ready(self):
        from core.registry import register_nav

        register_nav("core", "All Reports", "report_index", icon="chart", order=50, section="Reports",
                     match="/reports")
