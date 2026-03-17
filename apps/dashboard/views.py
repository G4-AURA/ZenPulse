from __future__ import annotations

import json
from datetime import timedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.generic import DetailView, TemplateView

from apps.analytics.models import DailyDeveloperSnapshot, DailyProjectSnapshot
from apps.analytics.services.charts import ChartDataBuilder
from apps.analytics.services.metrics import MetricsService
from apps.analytics.services.rankings import RankingService
from apps.dashboard.forms import DashboardFilterForm
from apps.workitems.models import Developer, PullRequest, SourceConflict, Sprint, WorkItem


class FilteredDashboardMixin:
    metrics = MetricsService()

    def read_filters(self):
        form = DashboardFilterForm(self.request.GET)
        cleaned_data = {}
        if form.is_valid():
            cleaned_data = form.cleaned_data

        sprint = cleaned_data.get("sprint")
        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")
        developer = cleaned_data.get("developer")

        if sprint:
            date_from, date_to = sprint.start_date, sprint.end_date
        if not date_from or not date_to:
            active_sprint = self.metrics.active_sprint()
            date_to = date_to or (active_sprint.end_date if active_sprint else None)
            date_from = date_from or (date_to - timedelta(days=30) if date_to else None)

        return {
            "form": form,
            "sprint": sprint,
            "date_from": date_from,
            "date_to": date_to,
            "developer": developer,
        }


class OverviewDashboardView(LoginRequiredMixin, FilteredDashboardMixin, TemplateView):
    template_name = "dashboard/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filters = self.read_filters()
        date_from = filters["date_from"]
        date_to = filters["date_to"]
        sprint = filters["sprint"] or self.metrics.active_sprint()

        chart_builder = ChartDataBuilder()
        throughput = chart_builder.throughput_trend(date_from, date_to) if date_from and date_to else {"labels": [], "datasets": []}

        context.update(
            {
                **filters,
                "active_sprint": sprint,
                "kpi_closed_tasks": WorkItem.objects.filter(
                    date_closed__date__gte=date_from,
                    date_closed__date__lte=date_to,
                    current_status=WorkItem.STATUS_CLOSED,
                ).count()
                if date_from and date_to
                else 0,
                "kpi_story_points": self.metrics.story_points_completed(date_from, date_to).value if date_from and date_to else 0,
                "kpi_overdue_tasks": len(self.metrics.overdue_tasks().value),
                "kpi_blocked_tasks": self.metrics.blocked_tasks().value,
                "kpi_prs_merged": PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to).count()
                if date_from and date_to
                else 0,
                "kpi_avg_merge_time": PullRequest.objects.filter(
                    merged_at__date__gte=date_from, merged_at__date__lte=date_to
                ).aggregate(avg=Avg("time_to_merge_hours"))["avg"]
                if date_from and date_to
                else None,
                "kpi_unassigned_backlog": self.metrics.unassigned_backlog().value,
                "throughput_chart": throughput,
                "throughput_chart_json": json.dumps(throughput),
                "latest_project_snapshots": DailyProjectSnapshot.objects.order_by("-snapshot_date")[:14],
                "conflicts_open": SourceConflict.objects.filter(resolution_status=SourceConflict.STATUS_OPEN).count(),
            }
        )
        return context


class SprintDashboardView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/sprint_dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sprint_id = self.request.GET.get("sprint")
        sprint = get_object_or_404(Sprint, id=sprint_id) if sprint_id else MetricsService().active_sprint()
        chart_builder = ChartDataBuilder()

        context.update(
            {
                "sprint": sprint,
                "sprints": Sprint.objects.order_by("-start_date"),
                "daily_completion_chart": chart_builder.daily_sprint_progress(sprint),
                "daily_points_chart": chart_builder.daily_sprint_progress(sprint),
                "daily_completion_chart_json": json.dumps(chart_builder.daily_sprint_progress(sprint)),
                "daily_points_chart_json": json.dumps(chart_builder.daily_sprint_progress(sprint)),
                "blocked_count": WorkItem.objects.filter(is_blocked=True).count(),
                "overdue_count": len(MetricsService().overdue_tasks().value),
                "rankings": RankingService().build_rankings(sprint.start_date, sprint.end_date) if sprint else {},
            }
        )
        return context


class RankingsView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/rankings.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metrics = MetricsService()
        sprint = metrics.active_sprint()
        if sprint:
            rankings = RankingService().build_rankings(sprint.start_date, sprint.end_date)
        else:
            rankings = {"tasks_closed": [], "points_completed": [], "commits": [], "prs_merged": [], "reviews": []}
        context["rankings"] = rankings
        context["sprint"] = sprint
        return context


class DeveloperDetailView(LoginRequiredMixin, DetailView):
    template_name = "dashboard/developer_detail.html"
    model = Developer
    context_object_name = "developer"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        developer = self.object
        context.update(
            {
                "work_items": WorkItem.objects.filter(assignee=developer).order_by("-updated_at")[:50],
                "pull_requests": PullRequest.objects.filter(author=developer).order_by("-created_at_github")[:50],
                "snapshots": DailyDeveloperSnapshot.objects.filter(developer=developer).order_by("-snapshot_date")[:30],
            }
        )
        return context


class PullRequestAnalyticsView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/pull_request_analytics.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pull_requests"] = PullRequest.objects.select_related("author").order_by("-created_at_github")[:100]
        metrics = MetricsService()
        active_sprint = metrics.active_sprint()
        context["review_participation"] = (
            metrics.review_participation(
                date_from=active_sprint.start_date,
                date_to=active_sprint.end_date,
            ).value
            if active_sprint
            else []
        )
        return context


class TrendsView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/trends.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metrics = MetricsService()
        sprint = metrics.active_sprint()
        if sprint:
            date_from, date_to = sprint.start_date, sprint.end_date
        else:
            today = timezone.localdate()
            date_from, date_to = today - timedelta(days=30), today

        throughput_chart = ChartDataBuilder().throughput_trend(date_from, date_to)
        context["throughput_chart"] = throughput_chart
        context["throughput_chart_json"] = json.dumps(throughput_chart)
        context["project_snapshots"] = DailyProjectSnapshot.objects.filter(snapshot_date__gte=date_from, snapshot_date__lte=date_to)
        return context
