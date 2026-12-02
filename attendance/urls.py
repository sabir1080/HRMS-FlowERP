from django.urls import path

from . import views

urlpatterns = [
    path("", views.attendance_home, name="attendance_home"),
    path("roll-call/<int:shift_pk>/", views.roll_call, name="roll_call"),
    path("roster/", views.roster_month, name="roster_month"),
    path("roster/generate/", views.roster_generate, name="roster_generate"),
    path("roster/cell/", views.roster_cell, name="roster_cell"),
    path("roster/patterns/", views.patterns, name="roster_patterns"),
    path("roster/assign/", views.rotation_assign, name="roster_assign"),
]
