from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Avg, Count, Sum

from apps.analytics.services.metrics import MetricsService
from apps.workitems.models import Commit, PullRequest, ReviewEvent, WorkItem


class ChartDataBuilder:
    def __init__(self) -> None:
        self.metrics = MetricsService()

    def throughput_trend(self, date_from: date, date_to: date, queryset=None) -> dict:
        trend = self.metrics.throughput_trend(date_from, date_to, queryset=queryset).value
        return {
            "labels": [row["date"] for row in trend],
            "datasets": [
                {
                    "label": "Completed",
                    "data": [row["completed"] for row in trend],
                    "borderColor": "#0f766e",
                    "backgroundColor": "rgba(15,118,110,0.25)",
                },
                {
                    "label": "7d Rolling Avg",
                    "data": [row["rolling_avg_7d"] for row in trend],
                    "borderColor": "#0ea5e9",
                    "backgroundColor": "rgba(14,165,233,0.2)",
                },
            ],
        }

    def daily_sprint_progress(self, sprint) -> dict:
        if not sprint:
            return {"labels": [], "datasets": []}
        return self.throughput_trend(sprint.start_date, sprint.end_date)

    def daily_sprint_points(self, sprint) -> dict:
        if not sprint:
            return {"labels": [], "datasets": []}

        scoped_items = sprint.sprint_workitems.values_list("work_item_id", flat=True)
        total_planned = float(
            WorkItem.objects.filter(
                id__in=scoped_items,
                estimate_points__isnull=False,
            ).aggregate(total=Sum("estimate_points"))["total"]
            or 0
        )

        points_by_day = {
            row["date_closed__date"].isoformat(): float(row["total"] or 0)
            for row in WorkItem.objects.filter(
                id__in=scoped_items,
                current_status=WorkItem.STATUS_CLOSED,
                date_closed__date__gte=sprint.start_date,
                date_closed__date__lte=sprint.end_date,
                estimate_points__isnull=False,
            )
            .values("date_closed__date")
            .annotate(total=Sum("estimate_points"))
        }

        labels: list[str] = []
        daily_points: list[float] = []
        cumulative_points: list[float] = []
        ideal_cumulative: list[float] = []
        pointer = sprint.start_date
        cumulative = 0.0
        sprint_length = max((sprint.end_date - sprint.start_date).days + 1, 1)
        day_index = 0
        while pointer <= sprint.end_date:
            key = pointer.isoformat()
            labels.append(key)
            points = points_by_day.get(key, 0.0)
            cumulative += points
            daily_points.append(points)
            cumulative_points.append(round(cumulative, 2))
            ideal_cumulative.append(round((total_planned / sprint_length) * (day_index + 1), 2))
            day_index += 1
            pointer += timedelta(days=1)

        return {
            "labels": labels,
            "datasets": [
                {"label": "Daily Points Completed", "data": daily_points, "borderColor": "#9333ea", "backgroundColor": "rgba(147,51,234,0.15)"},
                {"label": "Cumulative Points Completed", "data": cumulative_points, "borderColor": "#0f766e", "backgroundColor": "rgba(15,118,110,0.12)"},
                {"label": "Ideal Cumulative Pace", "data": ideal_cumulative, "borderColor": "#334155", "backgroundColor": "rgba(51,65,85,0.1)", "borderDash": [6, 4]},
            ],
        }

    def engineering_activity(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> dict:
        labels: list[str] = []
        commits_by_day = {
            row["committed_at__date"].isoformat(): row["total"]
            for row in self.metrics.branch_commit_queryset(
                Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
                branch=branch,
            )
            .values("committed_at__date")
            .annotate(total=Count("id"))
        }
        prs_by_day = {
            row["merged_at__date"].isoformat(): row["total"]
            for row in self.metrics.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            .values("merged_at__date")
            .annotate(total=Count("id"))
        }
        reviews_by_day = {
            row["submitted_at__date"].isoformat(): row["total"]
            for row in self.metrics.branch_review_queryset(
                ReviewEvent.objects.filter(submitted_at__date__gte=date_from, submitted_at__date__lte=date_to),
                branch=branch,
            )
            .values("submitted_at__date")
            .annotate(total=Count("id"))
        }

        commits_data: list[int] = []
        prs_data: list[int] = []
        reviews_data: list[int] = []
        pointer = date_from
        while pointer <= date_to:
            key = pointer.isoformat()
            labels.append(key)
            commits_data.append(commits_by_day.get(key, 0))
            prs_data.append(prs_by_day.get(key, 0))
            reviews_data.append(reviews_by_day.get(key, 0))
            pointer += timedelta(days=1)

        return {
            "labels": labels,
            "datasets": [
                {"label": "Commits", "data": commits_data, "borderColor": "#1d4ed8", "backgroundColor": "rgba(29,78,216,0.15)"},
                {"label": "PRs Merged", "data": prs_data, "borderColor": "#047857", "backgroundColor": "rgba(4,120,87,0.15)"},
                {"label": "Reviews", "data": reviews_data, "borderColor": "#a16207", "backgroundColor": "rgba(161,98,7,0.15)"},
            ],
        }

    def merge_time_trend(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> dict:
        labels: list[str] = []
        branch_prs = self.metrics.branch_pr_queryset(
            PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
            branch=branch,
        )
        avg_by_day = {
            row["merged_at__date"].isoformat(): float(row["avg_merge_hours"] or 0)
            for row in branch_prs
            .values("merged_at__date")
            .annotate(avg_merge_hours=Avg("time_to_merge_hours"))
        }
        merged_count_by_day = {
            row["merged_at__date"].isoformat(): row["total"]
            for row in branch_prs
            .values("merged_at__date")
            .annotate(total=Count("id"))
        }

        avg_data: list[float] = []
        count_data: list[int] = []
        pointer = date_from
        while pointer <= date_to:
            key = pointer.isoformat()
            labels.append(key)
            avg_data.append(avg_by_day.get(key, 0))
            count_data.append(merged_count_by_day.get(key, 0))
            pointer += timedelta(days=1)

        return {
            "labels": labels,
            "datasets": [
                {"label": "Avg Merge Hours", "data": avg_data, "borderColor": "#b45309", "backgroundColor": "rgba(180,83,9,0.15)", "yAxisID": "y"},
                {"label": "Merged PR Count", "data": count_data, "borderColor": "#334155", "backgroundColor": "rgba(51,65,85,0.15)", "yAxisID": "y1"},
            ],
        }

    def code_churn_trend(self, date_from: date, date_to: date, branch: str = PullRequest.BRANCH_DEVELOP) -> dict:
        labels: list[str] = []
        additions_by_day = {
            row["merged_at__date"].isoformat(): int(row["total"] or 0)
            for row in self.metrics.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            .values("merged_at__date")
            .annotate(total=Sum("additions"))
        }
        deletions_by_day = {
            row["merged_at__date"].isoformat(): int(row["total"] or 0)
            for row in self.metrics.branch_pr_queryset(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to),
                branch=branch,
            )
            .values("merged_at__date")
            .annotate(total=Sum("deletions"))
        }

        additions_data: list[int] = []
        deletions_data: list[int] = []
        pointer = date_from
        while pointer <= date_to:
            key = pointer.isoformat()
            labels.append(key)
            additions_data.append(additions_by_day.get(key, 0))
            deletions_data.append(deletions_by_day.get(key, 0))
            pointer += timedelta(days=1)

        return {
            "labels": labels,
            "datasets": [
                {"label": "Additions", "data": additions_data, "borderColor": "#15803d", "backgroundColor": "rgba(21,128,61,0.15)"},
                {"label": "Deletions", "data": deletions_data, "borderColor": "#b91c1c", "backgroundColor": "rgba(185,28,28,0.15)"},
            ],
        }
