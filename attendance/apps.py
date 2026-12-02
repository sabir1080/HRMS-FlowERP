from django.apps import AppConfig


class AttendanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "attendance"
    verbose_name = "Attendance & Duty Roster"

    def ready(self):
        from calendar import month_name

        from django import forms

        from core import audit
        from core.registry import register_dashboard, register_feature, register_nav, register_profile_tab
        from reports.registry import register_filter

        from . import reports  # noqa: F401
        from .dashboard import attendance_dashboard, attendance_profile_tab
        from .models import EmployeeRotation, RosterEntry, RotationPattern

        audit.track(RotationPattern, EmployeeRotation)

        register_feature("attendance", "Attendance", "module",
                         "Shift-wise roll call / haazri, absentee aur late reports.", order=40)
        register_feature("roster", "Duty Roster", "module",
                         "Rotation patterns, mahana duty roster, shift ki minimum nafri.", order=50)

        register_nav("attendance", "Attendance", "attendance_home", icon="check", order=30, section="Modules",
                     match="/attendance/")
        register_nav("roster", "Duty Roster", "roster_month", icon="calendar", order=31, section="Modules",
                     match="/attendance/roster/")
        register_nav("roster", "Rotation Patterns", "roster_patterns", icon="repeat", order=928,
                     section="Administration", action="settings", match="/attendance/roster/patterns")

        register_dashboard("attendance", attendance_dashboard, order=15)
        register_profile_tab("attendance", "attendance", "Duty & Haazri", "clock", "attendance/profile_tab.html",
                             attendance_profile_tab, order=20)

        register_filter("month", lambda: forms.TypedChoiceField(
            label="Month", required=False, coerce=int, empty_value=None,
            choices=[("", "Mojooda mahina")] + [(i, month_name[i]) for i in range(1, 13)]))
