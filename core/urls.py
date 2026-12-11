from django.urls import path

from . import views, views_system

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("me/", views.my_portal, name="my_portal"),
    path("settings/features/", views.feature_control, name="feature_control"),
    path("settings/masters/", views.master_list, name="master_list"),
    path("settings/masters/<slug:kind>/", views.master_list, name="master_list_kind"),
    path("settings/organisation/", views.site_settings, name="site_settings"),
    path("settings/audit/", views.audit_log, name="audit_log"),
    path("settings/system/", views_system.system_page, name="system"),
    path("settings/system/backup/", views_system.system_backup, name="system_backup"),
    path("settings/system/backup/<str:name>/download/", views_system.system_backup_download, name="system_backup_download"),
    path("settings/system/backup/<str:name>/delete/", views_system.system_backup_delete, name="system_backup_delete"),
    path("settings/system/update/", views_system.system_update, name="system_update"),
    path("settings/system/restore/", views_system.system_restore, name="system_restore"),
    path("settings/system/restart/", views_system.system_restart, name="system_restart"),
    path("settings/system/stop/", views_system.system_stop, name="system_stop"),
    path("settings/system/autostart/", views_system.system_autostart, name="system_autostart"),
    path("system/ping/", views_system.system_ping, name="system_ping"),
]
