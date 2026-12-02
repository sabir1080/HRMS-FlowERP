from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Users & Roles"

    def ready(self):
        from core import audit
        from core.registry import register_nav

        from .models import User

        audit.track(User)
        register_nav(
            key="users", label="Users & Roles", url_name="user_list", icon="shield",
            order=910, section="Administration", action="settings",
        )
