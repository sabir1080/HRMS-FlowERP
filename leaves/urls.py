from django.urls import path

from . import views

urlpatterns = [
    path("", views.leave_home, name="leave_home"),
    path("register/", views.leave_list, name="leave_list"),
    path("new/", views.leave_form, name="leave_create"),
    path("<int:pk>/edit/", views.leave_form, name="leave_update"),
    path("<int:pk>/cancel/", views.leave_cancel, name="leave_cancel"),
    path("balances/", views.balance_list, name="leave_balances"),
    path("card/<int:emp_pk>/", views.leave_card, name="leave_card"),
    path("opening/", views.opening_balances, name="leave_opening"),
    path("adjust/", views.adjustment, name="leave_adjust"),
    path("types/", views.leave_types, name="leave_types"),
    path("years/", views.leave_years, name="leave_years"),
    path("years/<int:pk>/close/", views.year_close, name="leave_year_close"),
    path("api/balance/", views.balance_api, name="leave_balance_api"),
    path("<int:pk>/", views.leave_detail, name="leave_detail"),
    path("approvals/", views.leave_approvals, name="leave_approvals"),
    path("approval-chain/", views.approval_steps, name="leave_approval_steps"),
    path("my/apply/", views.my_leave_apply, name="my_leave_apply"),
    path("my/<int:pk>/withdraw/", views.my_leave_cancel, name="my_leave_cancel"),
]
