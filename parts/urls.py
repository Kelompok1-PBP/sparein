from django.urls import path

from parts import api_views, views

app_name = "parts"
urlpatterns = [
    path("parts/", views.part_list, name="list"),
    # create dan sync harus di atas <slug> biar ga dianggap slug
    path("parts/create/", views.part_create, name="create"),
    path("parts/sync/", views.part_sync, name="sync"),
    path("parts/<slug:slug>/", views.part_detail, name="detail"),
    path("parts/<slug:slug>/edit/", views.part_edit, name="edit"),
    path("parts/<slug:slug>/delete/", views.part_delete, name="delete"),
    path("api/parts/", views.part_api, name="api"),
    # API DRF buat aplikasi mobile, router /api/v1/ di sparein/urls.py ga nangkep path ini
    path("api/v1/parts/", api_views.part_list_v1, name="api-v1-list"),
    path("api/v1/parts/<slug:slug>/", api_views.part_detail_v1, name="api-v1-detail"),
]
