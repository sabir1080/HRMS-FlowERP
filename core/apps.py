from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "System"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed

        from . import audit
        from .features import sync_feature_flags
        from .models import Branch, Rank, Shift, SiteSetting, Unit, WorkNature
        from .registry import register_feature, register_nav, register_planned_module

        from django.db.models.signals import post_delete, post_save

        from .models import AllowedComputer
        from .security import clear_remote_cache

        audit.track(Rank, Shift, Branch, WorkNature, Unit, SiteSetting, AllowedComputer)
        for model in (AllowedComputer, SiteSetting):
            post_save.connect(clear_remote_cache, sender=model, dispatch_uid=f"remote_cache_save_{model.__name__}")
            post_delete.connect(clear_remote_cache, sender=model, dispatch_uid=f"remote_cache_del_{model.__name__}")

        # Core features
        register_feature("audit_log", "Audit Log", "feature",
                         "Har tabdeeli ka record: kisne, kab, kya badla.", order=10)
        register_feature("excel_export", "Excel Export", "feature",
                         "Lists aur reports ko Excel (.xlsx) mein download karna.", order=20)
        register_feature("print_view", "Print / PDF", "feature",
                         "Reports aur profile ka print / PDF.", order=30)

        # Modules that are planned but not installed yet. When their app is
        # added to INSTALLED_APPS it registers itself and replaces these.
        register_planned_module("leave", "Leave Management",
                                "CL, EL, Medical leave, balance aur leave record.", 30)
        register_planned_module("attendance", "Attendance",
                                "Shift-wise haazri, roll call, biometric.", 40)
        register_planned_module("roster", "Duty Roster",
                                "Shift rotation aur duty roster.", 50)
        register_planned_module("payroll", "Payroll",
                                "Tankhwah, allowances aur deductions.", 60)

        register_nav("core", "Dashboard", "dashboard", icon="home", order=1, section="Main")
        register_nav("core", "My Portal", "my_portal", icon="user", order=2, section="Main", action="self",
                     match="/me/")
        register_nav("core", "Feature Control", "feature_control", icon="toggle", order=900,
                     section="Administration", action="settings", match="/settings/features")
        register_nav("core", "Master Data", "master_list", icon="layers", order=920,
                     section="Administration", action="settings", match="/settings/masters")
        register_nav("core", "Organisation", "site_settings", icon="settings", order=930,
                     section="Administration", action="settings", match="/settings/organisation")
        register_nav("audit_log", "Audit Log", "audit_log", icon="history", order=940,
                     section="Administration", action="audit", match="/settings/audit")
        register_nav("core", "Backup & Update", "system", icon="database", order=950,
                     section="Administration", action="settings", match="/settings/system")
        register_nav("core", "Doosre Computers", "computers", icon="grid", order=960,
                     section="Administration", action="settings", match="/settings/computers")

        # 'core' is always on; it exists so nav items can reference it.
        register_feature("core", "Core System", "system", "Hamesha ON", order=0)

        post_migrate.connect(sync_feature_flags, sender=self, dispatch_uid="sync_feature_flags")

        def on_login(sender, request, user, **kw):
            audit.set_current(user, audit.client_ip(request))
            audit.log("login", user, description="Logged in")

        def on_logout(sender, request, user, **kw):
            if user:
                audit.log("logout", user, description="Logged out")

        def on_login_failed(sender, credentials, request=None, **kw):
            audit.log("login_failed", None, description=f"Failed login for '{credentials.get('username', '')}'")

        user_logged_in.connect(on_login, dispatch_uid="audit_login")
        user_logged_out.connect(on_logout, dispatch_uid="audit_logout")
        user_login_failed.connect(on_login_failed, dispatch_uid="audit_login_failed")
