from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import DetailView, ListView, TemplateView

from apps.sync.models import RawApiPayload
from .filters import WorkItemFilter
from .models import SourceConflict, WorkItem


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
        context["today"] = timezone.localdate()
        params = self.request.GET.copy()
        params.pop("page", None)
        context["query_params"] = params.urlencode()
        return context


class WorkItemDetailView(LoginRequiredMixin, DetailView):
    template_name = "workitems/detail.html"
    model = WorkItem
    context_object_name = "work_item"


class DataQualityView(LoginRequiredMixin, TemplateView):
    template_name = "workitems/conflicts.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        latest_issue_payload = (
            RawApiPayload.objects.filter(source=RawApiPayload.SOURCE_GITHUB, endpoint_or_query_name="issues")
            .order_by("-created_at")
            .first()
        )
        issue_numbers: set[int] = set()
        if latest_issue_payload:
            for issue in latest_issue_payload.payload_json:
                if issue.get("pull_request"):
                    continue
                number = issue.get("number")
                if number is not None:
                    issue_numbers.add(int(number))

        github_issue_scope = WorkItem.objects.filter(github_issue_number__in=issue_numbers) if issue_numbers else WorkItem.objects.filter(
            github_issue_number__isnull=False,
            github_node_id__isnull=False,
        )
        context.update(
            {
                "open_conflicts": SourceConflict.objects.filter(resolution_status=SourceConflict.STATUS_OPEN).select_related("work_item"),
                "all_conflicts": SourceConflict.objects.select_related("work_item").order_by("-detected_at")[:200],
                "missing_assignees": WorkItem.objects.filter(is_unassigned=True).count(),
                "tracked_github_issues": github_issue_scope.count(),
                "missing_estimates": github_issue_scope.filter(estimate_points__isnull=True).count(),
                "missing_sprint_assignments": WorkItem.objects.filter(workitem_sprints__isnull=True).count(),
            }
        )
        return context
