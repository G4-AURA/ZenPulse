from django.urls import path

from .views import SyncCenterView, SyncHistoryView, SyncNowView

app_name = "sync"

urlpatterns = [
    path("", SyncCenterView.as_view(), name="center"),
    path("now/", SyncNowView.as_view(), name="sync_now"),
    path("history/", SyncHistoryView.as_view(), name="history"),
]
