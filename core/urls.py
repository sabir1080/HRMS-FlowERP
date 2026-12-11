from django.urls import path

from . import views, views_computers, views_system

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
    path("settings/system/test-data/", views_system.system_demo, name="system_demo"),
    path("settings/system/autostart/", views_system.system_autostart, name="system_autostart"),
    path("system/ping/", views_system.system_ping, name="system_ping"),
    path("settings/computers/", views_computers.computers, name="computers"),
    path("settings/computers/switch/", views_computers.computers_toggle, name="computers_toggle"),
    path("settings/computers/<int:pk>/delete/", views_computers.computers_delete, name="computers_delete"),
    path("settings/computers/firewall/", views_computers.computers_firewall, name="computers_firewall"),
]
