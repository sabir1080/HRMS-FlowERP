from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("me/", views.my_portal, name="my_portal"),
    path("settings/features/", views.feature_control, name="feature_control"),
    path("settings/masters/", views.master_list, name="master_list"),
    path("settings/masters/<slug:kind>/", views.master_list, name="master_list_kind"),
    path("settings/organisation/", views.site_settings, name="site_settings"),
    path("settings/audit/", views.audit_log, name="audit_log"),
    path("settings/backup/", views.backup_download, name="backup_download"),
]
