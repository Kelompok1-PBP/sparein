from django.contrib import admin
from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from core import api as core_api
from devices.api import DeviceViewSet
from guides.views import guide_api
from journal.api import JournalViewSet
from journal.views import journal_summary_api

router = DefaultRouter()
router.register("devices", DeviceViewSet, basename="device")
router.register("journal", JournalViewSet, basename="journal")

urlpatterns = [
    path("api/v1/auth/token/", obtain_auth_token, name="api-token"),
    path("api/v1/auth/register/", core_api.register, name="api-register"),
    path("api/v1/auth/me/", core_api.me, name="api-me"),
    path("api/v1/auth/logout/", core_api.logout, name="api-logout"),
    path("api/v1/", include(router.urls)),
    path("api/v1/", include("diagnostics.api_urls")),
    path("guides/", include("guides.urls")),
    path("journal/", include("journal.urls")),
    path("api/guides/", guide_api, name="guide-api"),
    path("api/journal/summary/", journal_summary_api, name="journal-summary-api"),
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("devices.urls")),
    path("", include("diagnostics.urls")),
    path("", include("parts.urls")),
    path("", include("core.urls")),
]
