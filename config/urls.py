from django.contrib import admin
from django.urls import include, path, re_path

from core import views as core_views

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("core.urls")),
    path("employees/", include("employees.urls")),
    path("reports/", include("reports.urls")),
    path("leave/", include("leaves.urls")),
    path("attendance/", include("attendance.urls")),
    path("payroll/", include("payroll.urls")),
    re_path(r"^media/(?P<path>.+)$", core_views.protected_media, name="protected_media"),
]

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
