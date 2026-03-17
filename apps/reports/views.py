from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import TemplateView

from apps.reports.services import SprintPdfRenderer, SprintReportContextBuilder
from apps.workitems.models import Sprint


class ReportExportView(LoginRequiredMixin, TemplateView):
    template_name = "reports/export.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sprint_id = self.request.GET.get("sprint")
        sprint = get_object_or_404(Sprint, id=sprint_id) if sprint_id else None
        context["sprints"] = Sprint.objects.order_by("-start_date")
        context["selected_sprint"] = sprint
        context["preview"] = SprintReportContextBuilder().build(sprint) if sprint else None
        return context


class SprintPdfView(LoginRequiredMixin, View):
    def get(self, request, sprint_id: int):
        sprint = get_object_or_404(Sprint, id=sprint_id)
        context = SprintReportContextBuilder().build(sprint)
        html = SprintPdfRenderer().render_html(context)

        try:
            from weasyprint import HTML

            pdf = HTML(string=html, base_url=request.build_absolute_uri("/")).write_pdf()
            response = HttpResponse(pdf, content_type="application/pdf")
            response["Content-Disposition"] = f'attachment; filename="sprint_{sprint.id}_summary.pdf"'
            return response
        except Exception:
            return HttpResponse(html)
