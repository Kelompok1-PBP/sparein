from django.urls import path

from diagnostics import api_views

app_name = "diagnostics-api"

urlpatterns = [
    path("symptoms/", api_views.symptom_list, name="symptom-list"),
    path("symptoms/<slug:slug>/", api_views.symptom_detail, name="symptom-detail"),
    path("diagnose/", api_views.diagnose, name="diagnose"),
]
