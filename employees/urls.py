from django.urls import path

from . import views

urlpatterns = [
    path("", views.employee_list, name="employee_list"),
    path("new/", views.employee_create, name="employee_create"),
    path("<int:pk>/", views.employee_detail, name="employee_detail"),
    path("<int:pk>/edit/", views.employee_update, name="employee_update"),
    path("<int:pk>/delete/", views.employee_delete, name="employee_delete"),
    path("<int:pk>/posting/new/", views.stint_create, name="stint_create"),
    path("<int:pk>/transfer/", views.stint_transfer, name="stint_transfer"),
    path("posting/<int:pk>/edit/", views.stint_edit, name="stint_edit"),
    path("posting/<int:pk>/delete/", views.stint_delete, name="stint_delete"),
]
