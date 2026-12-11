from django.apps import AppConfig


class EmployeesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "employees"
    verbose_name = "Employees"

    def ready(self):
        from core import audit
        from core.registry import register_dashboard, register_feature, register_nav

        from . import reports  # noqa: F401  (registers employee reports)
        from .dashboard import employee_dashboard
        from .models import Employee, PostingStint

        audit.track(Employee, PostingStint)

        register_feature("employees", "Employee Record", "module",
                         "Employees ka mukammal record: personal, service, contact.", order=10)
        register_feature("postings", "Posting / Transfer", "module",
                         "Police-15, Calling Center par aamad aur rawangi ka record (kai dafa).", order=20)
        register_feature("contact_history", "Mobile number history", "feature",
                         "Mobile number badalne par purana number mehfooz rahe.", order=40)
        register_feature("employee_photo", "Employee photo", "feature",
                         "Profile par tasveer.", order=50)

        register_nav("employees", "Employees", "employee_list", icon="users", order=10,
                     section="Main", match="/employees")

        from django import forms

        from reports.registry import register_filter

        register_filter("employee", lambda: forms.ModelChoiceField(
            label="Employee", required=False, empty_label="Employee chunein",
            queryset=Employee.objects.select_related("rank").order_by("name")))
        register_dashboard("employees", employee_dashboard, order=10)
