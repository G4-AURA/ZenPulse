from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView, ListView, TemplateView

from .filters import WorkItemFilter
from .models import ExcelImportRow, SourceConflict, WorkItem


class WorkItemExplorerView(LoginRequiredMixin, ListView):
    template_name = "workitems/explorer.html"
    model = WorkItem
    context_object_name = "work_items"
    paginate_by = 50

    def get_queryset(self):
        queryset = WorkItem.objects.select_related("assignee").prefetch_related("workitem_sprints").order_by("-updated_at")
        self.filterset = WorkItemFilter(self.request.GET, queryset=queryset)
        return self.filterset.qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filterset"] = self.filterset
        return context


class WorkItemDetailView(LoginRequiredMixin, DetailView):
    template_name = "workitems/detail.html"
    model = WorkItem
    context_object_name = "work_item"


class DataQualityView(LoginRequiredMixin, TemplateView):
    template_name = "workitems/conflicts.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "open_conflicts": SourceConflict.objects.filter(resolution_status=SourceConflict.STATUS_OPEN).select_related("work_item"),
                "all_conflicts": SourceConflict.objects.select_related("work_item").order_by("-detected_at")[:200],
                "missing_assignees": WorkItem.objects.filter(is_unassigned=True).count(),
                "missing_estimates": WorkItem.objects.filter(estimate_points__isnull=True).count(),
                "missing_sprint_assignments": WorkItem.objects.filter(workitem_sprints__isnull=True).count(),
                "unmatched_excel_rows": ExcelImportRow.objects.filter(
                    import_status__in=[ExcelImportRow.STATUS_UNMATCHED, ExcelImportRow.STATUS_WARNING]
                ).order_by("-created_at")[:100],
            }
        )
        return context
