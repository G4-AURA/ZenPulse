from django.urls import path

from .views import DataQualityView, WorkItemDetailView, WorkItemExplorerView

app_name = "workitems"

urlpatterns = [
    path("", WorkItemExplorerView.as_view(), name="explorer"),
    path("conflicts/", DataQualityView.as_view(), name="conflicts"),
    path("<int:pk>/", WorkItemDetailView.as_view(), name="detail"),
]
