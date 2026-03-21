from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone

from apps.workitems.models import Commit, PullRequest, ReviewEvent, Sprint, WorkItem, WorkItemSprint


@dataclass
class MetricResult:
    value: Any
    methodology: str


class MetricsService:
    """Explicit and auditable metric methodology definitions."""

    @staticmethod
    def normalize_branch(branch: str | None) -> str:
        if branch == PullRequest.BRANCH_MAIN:
            return PullRequest.BRANCH_MAIN
        return PullRequest.BRANCH_DEVELOP

    def branch_commit_queryset(self, queryset=None, branch: str = PullRequest.BRANCH_DEVELOP):
        if queryset is None:
            queryset = Commit.objects.all()
        normalized = self.normalize_branch(branch)
        if normalized == PullRequest.BRANCH_MAIN:
            return queryset.filter(is_on_main_branch=True)
        return queryset.filter(is_on_develop_branch=True)

    def branch_pr_queryset(self, queryset=None, branch: str = PullRequest.BRANCH_DEVELOP):
        if queryset is None:
            queryset = PullRequest.objects.all()
        normalized = self.normalize_branch(branch)
        return queryset.filter(base_branch=normalized)

    def branch_review_queryset(self, queryset=None, branch: str = PullRequest.BRANCH_DEVELOP):
        if queryset is None:
            queryset = ReviewEvent.objects.all()
        normalized = self.normalize_branch(branch)
        return queryset.filter(pull_request__base_branch=normalized)

    def closed_tasks_per_sprint(self, sprint: Sprint) -> MetricResult:
        count = (
            WorkItem.objects.filter(
                date_closed__date__gte=sprint.start_date,
                date_closed__date__lte=sprint.end_date,
                current_status=WorkItem.STATUS_CLOSED,
            )
            .distinct()
            .count()
        )
        return MetricResult(value=count, methodology="count closed items by closed date inside sprint bounds")

    def closed_tasks_per_week(self, date_from: date, date_to: date) -> MetricResult:
        rows = (
            WorkItem.objects.filter(date_closed__date__gte=date_from, date_closed__date__lte=date_to)
            .extra(select={"week": "strftime('%%Y-%%W', date_closed)"})
            .values("week")
            .annotate(total=Count("id"))
            .order_by("week")
        )
        return MetricResult(value=list(rows), methodology="group by ISO-like week key from closed date")

    def lead_time_summary(self, queryset=None) -> MetricResult:
        queryset = queryset or WorkItem.objects.all()
        values = queryset.exclude(lead_time_hours__isnull=True).aggregate(avg=Avg("lead_time_hours"), total=Count("id"))
        return MetricResult(value=values, methodology="created_at to closed_at, prefers source timestamps")

    def cycle_time_summary(self, queryset=None) -> MetricResult:
        queryset = queryset or WorkItem.objects.all()
        values = queryset.exclude(cycle_time_hours__isnull=True).aggregate(avg=Avg("cycle_time_hours"), total=Count("id"))
        return MetricResult(
            value=values,
            methodology="GitHub-derived cycle time; prefers first linked commit to close, fallback created-to-closed",
        )

    def pr_count(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> MetricResult:
        rows = (
            self.branch_pr_queryset(
                PullRequest.objects.filter(created_at_github__date__gte=date_from, created_at_github__date__lte=date_to),
                branch=branch,
            )
            .values("author__github_username")
            .annotate(total=Count("id"))
            .order_by("-total")
        )
        return MetricResult(value=list(rows), methodology="count pull requests created by author in date range")

    def pr_merge_time(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> MetricResult:
        rows = (
            self.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            .values("author__github_username")
            .annotate(avg_merge_hours=Avg("time_to_merge_hours"), merged_count=Count("id"))
            .order_by("author__github_username")
        )
        return MetricResult(value=list(rows), methodology="PR merged_at minus created_at_github")

    def commit_count(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> MetricResult:
        rows = (
            self.branch_commit_queryset(
                Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
                branch=branch,
            )
            .values("author__github_username")
            .annotate(total=Count("id"))
            .order_by("-total")
        )
        return MetricResult(value=list(rows), methodology="count commits by commit author in date range")

    def story_points_completed(self, date_from: date, date_to: date) -> MetricResult:
        value = (
            WorkItem.objects.filter(
                date_closed__date__gte=date_from,
                date_closed__date__lte=date_to,
                current_status=WorkItem.STATUS_CLOSED,
            ).aggregate(total=Sum("estimate_points"))["total"]
            or Decimal("0")
        )
        return MetricResult(value=value, methodology="sum estimate_points for work items completed in range")

    def estimation_accuracy(self, date_from: date, date_to: date) -> MetricResult:
        queryset = WorkItem.objects.filter(
            date_closed__date__gte=date_from,
            date_closed__date__lte=date_to,
            estimate_points__isnull=False,
            cycle_time_hours__isnull=False,
        )
        rows = []
        for item in queryset:
            estimated = item.estimate_points or Decimal("0")
            actual = item.cycle_time_hours or Decimal("0")
            ratio = (actual / estimated) if estimated else None
            rows.append(
                {
                    "work_item_id": item.id,
                    "canonical_key": item.canonical_key,
                    "points_estimate": float(estimated),
                    "observed_cycle_hours": float(actual),
                    "hours_per_point": float(ratio) if ratio is not None else None,
                }
            )
        return MetricResult(
            value=rows,
            methodology="GitHub estimate labels vs observed cycle time as hours-per-point benchmark",
        )

    def overdue_queryset(self, today: date | None = None):
        today = today or timezone.localdate()
        return WorkItem.objects.filter(
            Q(excel_deadline__lt=today, current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS])
        )

    def overdue_tasks(self, today: date | None = None) -> MetricResult:
        rows = []
        for item in self.overdue_queryset(today=today):
            reason = []
            local_today = today or timezone.localdate()
            if item.excel_deadline and item.excel_deadline < local_today and item.current_status != WorkItem.STATUS_CLOSED:
                reason.append("deadline_passed_and_not_closed")
            rows.append({"work_item_id": item.id, "canonical_key": item.canonical_key, "rules": reason})
        return MetricResult(value=rows, methodology="GitHub milestone due date is in the past and item is still open")

    def blocked_tasks(self) -> MetricResult:
        value = WorkItem.objects.filter(is_blocked=True).count()
        return MetricResult(value=value, methodology="GitHub issue labels mapped to blocked semantics")

    def workload_by_person(self, sprint: Sprint | None = None) -> MetricResult:
        qs = WorkItem.objects.select_related("assignee").all()
        if sprint:
            workitem_ids = WorkItemSprint.objects.filter(sprint=sprint).values_list("work_item_id", flat=True)
            qs = qs.filter(id__in=workitem_ids)

        rows = (
            qs.values("assignee__github_username")
            .annotate(
                assigned_open_tasks=Count("id", filter=Q(current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS])),
                assigned_story_points=Sum("estimate_points"),
                assigned_estimated_hours=Sum("estimate_points"),
                overdue_assigned_tasks=Count(
                    "id",
                    filter=Q(
                        Q(excel_deadline__lt=timezone.localdate(), current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS])
                    ),
                ),
                unclosed_workload=Count("id", filter=Q(current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS])),
            )
            .order_by("assignee__github_username")
        )
        return MetricResult(
            value=list(rows),
            methodology="assigned open tasks, GitHub-derived estimates, and overdue by milestone due date per developer",
        )

    def throughput_trend(self, date_from: date, date_to: date, queryset=None) -> MetricResult:
        if date_to < date_from:
            date_from, date_to = date_to, date_from
        max_span_days = 366
        if (date_to - date_from).days > max_span_days:
            date_from = date_to - timedelta(days=max_span_days)

        queryset = queryset or WorkItem.objects.all()
        daily_counts: dict[str, int] = defaultdict(int)
        for item in queryset.filter(date_closed__date__gte=date_from, date_closed__date__lte=date_to):
            key = item.date_closed.date().isoformat() if item.date_closed else ""
            if key:
                daily_counts[key] += 1

        rows = []
        pointer = date_from
        rolling_window: list[int] = []
        while pointer <= date_to:
            key = pointer.isoformat()
            count = daily_counts.get(key, 0)
            rolling_window.append(count)
            if len(rolling_window) > 7:
                rolling_window.pop(0)
            rolling_avg = round(sum(rolling_window) / len(rolling_window), 2)
            rows.append({"date": key, "completed": count, "rolling_avg_7d": rolling_avg})
            pointer += timedelta(days=1)

        return MetricResult(
            value=rows,
            methodology="daily completion counts plus 7-day rolling average (window capped to last 366 days)",
        )

    def review_participation(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> MetricResult:
        rows = (
            self.branch_review_queryset(
                ReviewEvent.objects.filter(submitted_at__date__gte=date_from, submitted_at__date__lte=date_to),
                branch=branch,
            )
            .values("reviewer__github_username")
            .annotate(reviews_submitted=Count("id"), review_comments=Sum("review_comment_count"))
            .order_by("-reviews_submitted")
        )
        return MetricResult(value=list(rows), methodology="review submissions and review comment counts by reviewer")

    def unassigned_backlog(self) -> MetricResult:
        value = WorkItem.objects.filter(
            is_unassigned=True,
            current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS],
        ).count()
        return MetricResult(value=value, methodology="open/in-progress items without assignee")

    def daily_variation(self, sprint: Sprint) -> MetricResult:
        return self.throughput_trend(sprint.start_date, sprint.end_date)

    def active_sprint(self, when: date | None = None) -> Sprint | None:
        when = when or timezone.localdate()
        return (
            Sprint.objects.filter(start_date__lte=when, end_date__gte=when)
            .order_by("-is_active", "-start_date")
            .first()
        )

    def sprint_bounds_from_query(self, sprint: Sprint | None, date_from: str | None, date_to: str | None) -> tuple[date, date]:
        if sprint:
            return sprint.start_date, sprint.end_date
        if date_from and date_to:
            parsed_from = datetime.fromisoformat(date_from).date()
            parsed_to = datetime.fromisoformat(date_to).date()
            return parsed_from, parsed_to
        today = timezone.localdate()
        return today - timedelta(days=30), today
