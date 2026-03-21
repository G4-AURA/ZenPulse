from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Avg, Q, Sum
from django.utils import timezone

from apps.analytics.models import DailyDeveloperSnapshot, DailyProjectSnapshot
from apps.analytics.services.metrics import MetricsService
from apps.workitems.models import Commit, Developer, PullRequest, ReviewEvent, WorkItem, WorkItemSprint


class SnapshotService:
    def __init__(self) -> None:
        self.metrics = MetricsService()

    def create_or_update_today_snapshots(self, snapshot_date: date | None = None) -> tuple[DailyProjectSnapshot, int]:
        snapshot_date = snapshot_date or timezone.localdate()
        sprint = self.metrics.active_sprint(snapshot_date)

        project_snapshot, _ = DailyProjectSnapshot.objects.update_or_create(
            snapshot_date=snapshot_date,
            sprint=sprint,
            defaults=self._project_snapshot_defaults(snapshot_date, sprint),
        )

        developer_count = 0
        for developer in Developer.objects.filter(is_active=True):
            DailyDeveloperSnapshot.objects.update_or_create(
                snapshot_date=snapshot_date,
                sprint=sprint,
                developer=developer,
                defaults=self._developer_snapshot_defaults(snapshot_date, sprint, developer),
            )
            developer_count += 1

        return project_snapshot, developer_count

    def _project_scope_filter(self, sprint):
        if not sprint:
            return WorkItem.objects.all()
        workitem_ids = WorkItemSprint.objects.filter(sprint=sprint).values_list("work_item_id", flat=True)
        return WorkItem.objects.filter(id__in=workitem_ids)

    def _project_snapshot_defaults(self, snapshot_date: date, sprint):
        items = self._project_scope_filter(sprint)
        prs = PullRequest.objects.filter(created_at_github__date=snapshot_date)
        commits = Commit.objects.filter(committed_at__date=snapshot_date)
        reviews = ReviewEvent.objects.filter(submitted_at__date=snapshot_date)

        return {
            "total_open_tasks": items.filter(current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS]).count(),
            "total_closed_tasks": items.filter(current_status=WorkItem.STATUS_CLOSED).count(),
            "blocked_tasks": items.filter(is_blocked=True).count(),
            "overdue_tasks": items.filter(
                current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS],
                excel_deadline__lt=snapshot_date,
            ).count(),
            "story_points_open": items.filter(current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS]).aggregate(
                total=Sum("estimate_points")
            )["total"]
            or 0,
            "story_points_closed": items.filter(current_status=WorkItem.STATUS_CLOSED).aggregate(total=Sum("estimate_points"))["total"]
            or 0,
            "prs_opened": prs.count(),
            "prs_merged": prs.filter(merged_at__isnull=False).count(),
            "commits_count": commits.count(),
            "reviews_count": reviews.count(),
            "unassigned_tasks": items.filter(is_unassigned=True, current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS]).count(),
        }

    def _developer_snapshot_defaults(self, snapshot_date: date, sprint, developer: Developer):
        items = WorkItem.objects.filter(assignee=developer)
        if sprint:
            workitem_ids = WorkItemSprint.objects.filter(sprint=sprint).values_list("work_item_id", flat=True)
            items = items.filter(id__in=workitem_ids)

        prs = PullRequest.objects.filter(author=developer, created_at_github__date=snapshot_date)
        commits = Commit.objects.filter(author=developer, committed_at__date=snapshot_date)
        reviews = ReviewEvent.objects.filter(reviewer=developer, submitted_at__date=snapshot_date)

        return {
            "open_tasks": items.filter(current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS]).count(),
            "closed_tasks": items.filter(current_status=WorkItem.STATUS_CLOSED).count(),
            "blocked_tasks": items.filter(is_blocked=True).count(),
            "overdue_tasks": items.filter(
                Q(excel_deadline__lt=snapshot_date, current_status__in=[WorkItem.STATUS_OPEN, WorkItem.STATUS_IN_PROGRESS])
            ).count(),
            "story_points_completed": items.filter(current_status=WorkItem.STATUS_CLOSED).aggregate(total=Sum("estimate_points"))["total"]
            or 0,
            "estimated_hours": items.aggregate(total=Sum("estimate_points"))["total"],
            "actual_hours": items.aggregate(total=Sum("cycle_time_hours"))["total"],
            "commits_count": commits.count(),
            "prs_opened": prs.count(),
            "prs_merged": prs.filter(merged_at__isnull=False).count(),
            "reviews_count": reviews.count(),
            "avg_pr_merge_time_hours": prs.filter(merged_at__isnull=False).aggregate(avg=Avg("time_to_merge_hours"))["avg"],
        }

    def backfill(self, start_date: date, end_date: date) -> int:
        current = start_date
        count = 0
        while current <= end_date:
            self.create_or_update_today_snapshots(snapshot_date=current)
            count += 1
            current = current + timedelta(days=1)
        return count
