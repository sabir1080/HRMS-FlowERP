from django.apps import AppConfig


class LeavesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "leaves"
    verbose_name = "Leave Management"

    def ready(self):
        from django import forms

        from core import audit
        from core.registry import register_dashboard, register_feature, register_nav, register_profile_tab
        from reports.registry import register_filter

        from . import reports  # noqa: F401  (registers leave reports)
        from .dashboard import leave_dashboard, leave_profile_tab
        from .models import LeaveApplication, LeaveEntry, LeaveType, LeaveYear

        audit.track(LeaveApplication, LeaveType, LeaveYear, LeaveEntry)

        register_feature("leave", "Leave Management", "module",
                         "CL, EL, Medical leave: record, balance, leave card, year-end closing.", order=30)
        register_feature("leave_certificate", "Leave certificate upload", "feature",
                         "Medical waghaira ke certificate upload karna.", order=60)
        register_feature("leave_approval", "Online leave approval", "feature",
                         "Darkhwast → In-charge → DSP… approval chain, aur officials ka khud online apply karna.",
                         order=61)

        register_feature("leave_monthly_limit", "Leave ki mahana had", "feature",
                         "Optional: leave type mein 'ek mahine mein zyada se zyada' din ki pabandi lagu ho.",
                         default=True, order=62)

        from core.permissions import register_check

        from .models import ApprovalStep

        register_check("approve", lambda u: u.role == "admin" or ApprovalStep.objects.filter(
            approvers=u, is_active=True).exists())
        register_nav("leave_approval", "Leave Approvals", "leave_approvals", icon="check", order=19,
                     section="Modules", action="approve", match="/leave/approvals")
        register_nav("leave_approval", "Approval Chain", "leave_approval_steps", icon="layers", order=927,
                     section="Administration", action="settings", match="/leave/approval-chain")

        register_nav("leave", "Leave", "leave_home", icon="calendar", order=20, section="Modules", match="/leave/")
        register_nav("leave", "Leave Register", "leave_list", icon="list", order=21, section="Modules",
                     match="/leave/register")
        register_nav("leave", "Leave Balances", "leave_balances", icon="grid", order=22, section="Modules",
                     match="/leave/balances")
        register_nav("leave", "Leave Settings", "leave_types", icon="settings", order=925,
                     section="Administration", action="settings", match="/leave/types")
        register_nav("leave", "Leave Years", "leave_years", icon="calendar", order=926,
                     section="Administration", action="settings", match="/leave/years")

        register_dashboard("leave", leave_dashboard, order=20)
        register_profile_tab("leave", "leave", "Leave", "calendar", "leaves/profile_tab.html",
                             leave_profile_tab, order=10)

        register_filter("leave_type", lambda: forms.ModelChoiceField(
            label="Leave type", required=False, empty_label="Har qisam", queryset=LeaveType.objects.all()))
        register_filter("leave_year", lambda: forms.ModelChoiceField(
            label="Leave year", required=False, empty_label="Mojooda saal", queryset=LeaveYear.objects.all()))
