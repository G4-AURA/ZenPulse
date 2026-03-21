from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Sum
from django.utils import timezone
from django.views.generic import DetailView, TemplateView

from apps.analytics.models import DailyDeveloperSnapshot, DailyProjectSnapshot
from apps.analytics.services.charts import ChartDataBuilder
from apps.analytics.services.metrics import MetricsService
from apps.analytics.services.rankings import RankingService
from apps.dashboard.forms import DashboardFilterForm
from apps.workitems.models import Commit, Developer, PullRequest, ReviewEvent, Sprint, WorkItem


def empty_rankings() -> dict[str, list[dict]]:
    return {"tasks_closed": [], "points_completed": [], "commits": [], "prs_merged": [], "reviews": []}


class FilteredDashboardMixin:
    metrics = MetricsService()

    def read_filters(self):
        form_data = self.request.GET.copy()
        if "branch" not in form_data:
            form_data["branch"] = PullRequest.BRANCH_DEVELOP
        form = DashboardFilterForm(form_data)
        cleaned_data = {}
        if form.is_valid():
            cleaned_data = form.cleaned_data

        sprint = cleaned_data.get("sprint")
        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")
        developer = cleaned_data.get("developer")
        branch = self.metrics.normalize_branch(cleaned_data.get("branch") or PullRequest.BRANCH_DEVELOP)

        if sprint:
            date_from, date_to = sprint.start_date, sprint.end_date
        if not date_from or not date_to:
            active_sprint = self.metrics.active_sprint()
            date_to = date_to or (active_sprint.end_date if active_sprint else timezone.localdate())
            date_from = date_from or (active_sprint.start_date if active_sprint else date_to - timedelta(days=30))

        return {
            "form": form,
            "sprint": sprint,
            "date_from": date_from,
            "date_to": date_to,
            "developer": developer,
            "branch": branch,
        }


class OverviewDashboardView(LoginRequiredMixin, FilteredDashboardMixin, TemplateView):
    template_name = "dashboard/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filters = self.read_filters()
        date_from = filters["date_from"]
        date_to = filters["date_to"]
        developer = filters["developer"]
        branch = filters["branch"]
        sprint = filters["sprint"] or self.metrics.active_sprint()

        chart_builder = ChartDataBuilder()
        scoped_items = WorkItem.objects.all()
        if developer:
            scoped_items = scoped_items.filter(assignee=developer)

        throughput = (
            chart_builder.throughput_trend(date_from, date_to, queryset=scoped_items) if date_from and date_to else {"labels": [], "datasets": []}
        )

        closed_items = scoped_items.filter(
            date_closed__date__gte=date_from,
            date_closed__date__lte=date_to,
            current_status=WorkItem.STATUS_CLOSED,
        )
        overdue_items = scoped_items.filter(
            excel_deadline__lt=timezone.localdate(),
            current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS],
        )
        blocked_items = scoped_items.filter(is_blocked=True)
        pr_scope = self.metrics.branch_pr_queryset(
            PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
            branch=branch,
        )
        review_scope = self.metrics.branch_review_queryset(
            ReviewEvent.objects.filter(submitted_at__date__gte=date_from, submitted_at__date__lte=date_to),
            branch=branch,
        )
        if developer:
            pr_scope = pr_scope.filter(author=developer)
            review_scope = review_scope.filter(reviewer=developer)

        context.update(
            {
                **filters,
                "active_sprint": sprint,
                "kpi_closed_tasks": closed_items.count() if date_from and date_to else 0,
                "kpi_story_points": (closed_items.aggregate(total=Sum("estimate_points"))["total"] or Decimal("0"))
                if date_from and date_to
                else Decimal("0"),
                "kpi_overdue_tasks": overdue_items.count(),
                "kpi_blocked_tasks": blocked_items.count(),
                "kpi_prs_merged": pr_scope.count() if date_from and date_to else 0,
                "kpi_avg_merge_time": pr_scope.aggregate(avg=Avg("time_to_merge_hours"))["avg"] if date_from and date_to else None,
                "kpi_reviews_submitted": review_scope.count() if date_from and date_to else 0,
                "kpi_unassigned_backlog": scoped_items.filter(
                    is_unassigned=True,
                    current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS],
                ).count(),
                "throughput_chart": throughput,
                "throughput_chart_json": json.dumps(throughput),
                "latest_project_snapshots": DailyProjectSnapshot.objects.order_by("-snapshot_date")[:14],
            }
        )
        return context


class SprintDashboardView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/sprint_dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sprints = Sprint.objects.order_by("-start_date")
        sprint_id = self.request.GET.get("sprint")
        sprint = sprints.filter(id=sprint_id).first() if sprint_id else None
        if not sprint:
            sprint = MetricsService().active_sprint() or sprints.first()
        chart_builder = ChartDataBuilder()
        if sprint:
            period_start, period_end = sprint.start_date, sprint.end_date
            daily_completion_chart = chart_builder.daily_sprint_progress(sprint)
            daily_points_chart = chart_builder.daily_sprint_points(sprint)
            rankings = RankingService().build_rankings(period_start, period_end, sprint=sprint)
        else:
            period_end = timezone.localdate()
            period_start = period_end - timedelta(days=30)
            daily_completion_chart = chart_builder.throughput_trend(period_start, period_end)
            daily_points_chart = chart_builder.throughput_trend(period_start, period_end)
            rankings = RankingService().build_rankings(period_start, period_end)

        context.update(
            {
                "sprint": sprint,
                "selected_sprint_id": str(sprint.id) if sprint else "",
                "sprints": sprints,
                "period_start": period_start,
                "period_end": period_end,
                "daily_completion_chart": daily_completion_chart,
                "daily_points_chart": daily_points_chart,
                "daily_completion_chart_json": json.dumps(daily_completion_chart),
                "daily_points_chart_json": json.dumps(daily_points_chart),
                "blocked_count": WorkItem.objects.filter(is_blocked=True).count(),
                "overdue_count": len(MetricsService().overdue_tasks().value),
                "rankings": rankings if rankings else empty_rankings(),
            }
        )
        return context


class RankingsView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/rankings.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metrics = MetricsService()
        sprints = Sprint.objects.order_by("-start_date")
        sprint_id = self.request.GET.get("sprint")
        branch = metrics.normalize_branch(self.request.GET.get("branch") or PullRequest.BRANCH_DEVELOP)
        sprint = sprints.filter(id=sprint_id).first() if sprint_id else None
        if not sprint:
            sprint = metrics.active_sprint() or sprints.first()

        if sprint:
            rankings = RankingService().build_rankings(sprint.start_date, sprint.end_date, sprint=sprint, branch=branch)
            date_from, date_to = sprint.start_date, sprint.end_date
            sprint_commit_scope = Commit.objects.filter(linked_work_item__workitem_sprints__sprint=sprint)
            sprint_commit_scope = metrics.branch_commit_queryset(sprint_commit_scope, branch=branch)
            date_commit_scope = metrics.branch_commit_queryset(
                Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
                branch=branch,
            )
            commit_scope = sprint_commit_scope if sprint_commit_scope.exists() else date_commit_scope
            sprint_pr_scope = metrics.branch_pr_queryset(
                PullRequest.objects.filter(linked_work_item__workitem_sprints__sprint=sprint, merged_at__isnull=False),
                branch=branch,
            )
            date_pr_scope = metrics.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            pr_scope = sprint_pr_scope if sprint_pr_scope.exists() else date_pr_scope
            points_total = WorkItem.objects.filter(workitem_sprints__sprint=sprint).aggregate(total=Sum("estimate_points"))["total"] or Decimal("0")
        else:
            date_to = timezone.localdate()
            date_from = date_to - timedelta(days=30)
            rankings = RankingService().build_rankings(date_from, date_to, branch=branch)
            commit_scope = metrics.branch_commit_queryset(
                Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
                branch=branch,
            )
            pr_scope = metrics.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            points_total = WorkItem.objects.filter(
                date_closed__date__gte=date_from,
                date_closed__date__lte=date_to,
            ).aggregate(total=Sum("estimate_points"))["total"] or Decimal("0")

        churn = pr_scope.aggregate(additions=Sum("additions"), deletions=Sum("deletions"))
        context["rankings"] = rankings
        context["sprint"] = sprint
        context["sprints"] = sprints
        context["selected_sprint_id"] = str(sprint.id) if sprint else ""
        context["selected_branch"] = branch
        context["branch_options"] = [PullRequest.BRANCH_DEVELOP, PullRequest.BRANCH_MAIN]
        context["date_from"] = date_from
        context["date_to"] = date_to
        context["kpi_total_commits"] = commit_scope.count()
        context["kpi_total_points"] = points_total
        context["kpi_total_additions"] = int(churn.get("additions") or 0)
        context["kpi_total_deletions"] = int(churn.get("deletions") or 0)
        context["kpi_code_churn"] = int(churn.get("additions") or 0) + int(churn.get("deletions") or 0)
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
        metrics = MetricsService()
        sprints = Sprint.objects.order_by("-start_date")
        sprint_id = self.request.GET.get("sprint")
        branch = metrics.normalize_branch(self.request.GET.get("branch") or PullRequest.BRANCH_DEVELOP)
        sprint = sprints.filter(id=sprint_id).first() if sprint_id else None

        if sprint:
            date_from, date_to = sprint.start_date, sprint.end_date
        else:
            first_pr = metrics.branch_pr_queryset(PullRequest.objects.all(), branch=branch).order_by("created_at_github").first()
            date_to = timezone.localdate()
            date_from = first_pr.created_at_github.date() if first_pr else (date_to - timedelta(days=30))

        pr_scope = metrics.branch_pr_queryset(PullRequest.objects.select_related("author"), branch=branch).order_by("-created_at_github")
        pr_scope = pr_scope.filter(created_at_github__date__gte=date_from, created_at_github__date__lte=date_to)
        context["pull_requests"] = pr_scope[:100]
        context["review_participation"] = metrics.review_participation(date_from=date_from, date_to=date_to, branch=branch).value
        context["review_period_start"] = date_from
        context["review_period_end"] = date_to
        context["sprints"] = sprints
        context["selected_sprint_id"] = str(sprint.id) if sprint else ""
        context["selected_branch"] = branch
        context["branch_options"] = [PullRequest.BRANCH_DEVELOP, PullRequest.BRANCH_MAIN]
        return context


class TrendsView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard/trends.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        metrics = MetricsService()
        sprints = Sprint.objects.order_by("-start_date")
        sprint_id = self.request.GET.get("sprint")
        sprint = sprints.filter(id=sprint_id).first() if sprint_id else None
        branch = metrics.normalize_branch(self.request.GET.get("branch") or PullRequest.BRANCH_DEVELOP)

        if sprint:
            date_from, date_to = sprint.start_date, sprint.end_date
        else:
            today = timezone.localdate()
            first_pr = metrics.branch_pr_queryset(PullRequest.objects.all(), branch=branch).order_by("created_at_github").first()
            date_from, date_to = (first_pr.created_at_github.date() if first_pr else today - timedelta(days=30)), today

        chart_builder = ChartDataBuilder()
        throughput_chart = chart_builder.throughput_trend(date_from, date_to)
        activity_chart = chart_builder.engineering_activity(date_from, date_to, branch=branch)
        merge_time_chart = chart_builder.merge_time_trend(date_from, date_to, branch=branch)
        churn_chart = chart_builder.code_churn_trend(date_from, date_to, branch=branch)
        pr_scope = metrics.branch_pr_queryset(
            PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
            branch=branch,
        )
        churn = pr_scope.aggregate(additions=Sum("additions"), deletions=Sum("deletions"))

        context["throughput_chart"] = throughput_chart
        context["throughput_chart_json"] = json.dumps(throughput_chart)
        context["activity_chart"] = activity_chart
        context["activity_chart_json"] = json.dumps(activity_chart)
        context["merge_time_chart"] = merge_time_chart
        context["merge_time_chart_json"] = json.dumps(merge_time_chart)
        context["churn_chart"] = churn_chart
        context["churn_chart_json"] = json.dumps(churn_chart)
        context["trend_date_from"] = date_from
        context["trend_date_to"] = date_to
        context["selected_sprint_id"] = str(sprint.id) if sprint else ""
        context["sprints"] = sprints
        context["selected_branch"] = branch
        context["branch_options"] = [PullRequest.BRANCH_DEVELOP, PullRequest.BRANCH_MAIN]
        context["trend_closed_tasks"] = WorkItem.objects.filter(
            date_closed__date__gte=date_from,
            date_closed__date__lte=date_to,
            current_status=WorkItem.STATUS_CLOSED,
        ).count()
        context["trend_commits"] = metrics.branch_commit_queryset(
            Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
            branch=branch,
        ).count()
        context["trend_prs_merged"] = pr_scope.count()
        context["trend_reviews"] = metrics.branch_review_queryset(
            ReviewEvent.objects.filter(submitted_at__date__gte=date_from, submitted_at__date__lte=date_to),
            branch=branch,
        ).count()
        context["trend_avg_merge_time"] = pr_scope.aggregate(avg=Avg("time_to_merge_hours"))["avg"]
        context["trend_code_churn"] = int(churn.get("additions") or 0) + int(churn.get("deletions") or 0)
        context["project_snapshots"] = DailyProjectSnapshot.objects.filter(snapshot_date__gte=date_from, snapshot_date__lte=date_to)
        return context
