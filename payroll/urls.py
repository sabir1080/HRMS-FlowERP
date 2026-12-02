from django.urls import path

from . import views

urlpatterns = [
    path("", views.payroll_home, name="payroll_home"),
    path("run/<int:pk>/", views.run_detail, name="payroll_run"),
    path("run/<int:pk>/action/", views.run_action, name="payroll_run_action"),
    path("payslip/<int:pk>/", views.payslip_detail, name="payslip_detail"),
    path("payslip/<int:pk>/line/", views.payslip_line, name="payslip_line"),
    path("profiles/", views.profiles, name="pay_profiles"),
    path("profiles/<int:emp_pk>/", views.profile_edit, name="pay_profile_edit"),
    path("increment/", views.increment, name="pay_increment"),
    path("heads/", views.heads, name="pay_heads"),
    path("scales/", views.scales, name="pay_scales"),
]
