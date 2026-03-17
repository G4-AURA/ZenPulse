from django.urls import path

from .views import ReportExportView, SprintPdfView

app_name = "reports"

urlpatterns = [
    path("", ReportExportView.as_view(), name="export"),
    path("sprint/<int:sprint_id>/pdf/", SprintPdfView.as_view(), name="sprint_pdf"),
]
