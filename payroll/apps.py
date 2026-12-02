from django.apps import AppConfig


class PayrollConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "payroll"
    verbose_name = "Payroll"

    def ready(self):
        from core import audit
        from core.permissions import register_check
        from core.registry import register_dashboard, register_feature, register_nav, register_profile_tab

        from . import reports  # noqa: F401  (registers payroll reports)
        from .dashboard import payroll_dashboard, payroll_profile_tab
        from .models import EmployeePay, PayHead, PayScale, PaySetting

        audit.track(EmployeePay, PayHead, PayScale, PaySetting)

        register_feature("payroll", "Payroll", "module",
                         "Tankhwah: pay scales, allowances, deductions, mahana payroll, payslips, bank advice.",
                         order=60)

        # Salaries are private: only Admin and Clerk prepare payroll, only Admin finalizes.
        register_check("payroll", lambda u: u.role in ("admin", "clerk"))
        register_check("payroll_final", lambda u: u.role == "admin")

        register_nav("payroll", "Payroll", "payroll_home", icon="wallet", order=40, section="Modules",
                     action="payroll", match="/payroll/")
        register_nav("payroll", "Pay Profiles", "pay_profiles", icon="users", order=41, section="Modules",
                     action="payroll", match="/payroll/profiles")
        register_nav("payroll", "Pay Heads", "pay_heads", icon="settings", order=929, section="Administration",
                     action="settings", match="/payroll/heads")
        register_nav("payroll", "Pay Scales (BPS)", "pay_scales", icon="layers", order=930,
                     section="Administration", action="settings", match="/payroll/scales")

        register_dashboard("payroll", payroll_dashboard, order=30)
        register_profile_tab("payroll", "payroll", "Payroll", "wallet", "payroll/profile_tab.html",
                             payroll_profile_tab, order=30)
