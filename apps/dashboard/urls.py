from django.urls import path

from .views import (
    DeveloperDetailView,
    OverviewDashboardView,
    PullRequestAnalyticsView,
    RankingsView,
    SprintDashboardView,
    TrendsView,
)

app_name = "dashboard"

urlpatterns = [
    path("", OverviewDashboardView.as_view(), name="overview"),
    path("sprint/", SprintDashboardView.as_view(), name="sprint_dashboard"),
    path("rankings/", RankingsView.as_view(), name="rankings"),
    path("developers/<int:pk>/", DeveloperDetailView.as_view(), name="developer_detail"),
    path("pull-requests/", PullRequestAnalyticsView.as_view(), name="pull_requests"),
    path("trends/", TrendsView.as_view(), name="trends"),
]
