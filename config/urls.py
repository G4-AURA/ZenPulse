"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("sync/", include("apps.sync.urls")),
    path("workitems/", include("apps.workitems.urls")),
    path("reports/", include("apps.reports.urls")),
    path("commentary/", include("apps.commentary.urls")),
    path("", include("apps.dashboard.urls")),
]
