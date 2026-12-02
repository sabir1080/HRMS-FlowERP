from django.urls import path

from . import views

urlpatterns = [
    path("", views.report_index, name="report_index"),
    path("<slug:key>/", views.report_view, name="report_view"),
]
