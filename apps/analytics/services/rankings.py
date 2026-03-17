from __future__ import annotations

from datetime import date

from django.db.models import Avg, Count, Sum

from apps.workitems.models import Commit, PullRequest, ReviewEvent, WorkItem


class RankingService:
    def build_rankings(self, date_from: date, date_to: date) -> dict[str, list[dict]]:
        return {
            "tasks_closed": list(
                WorkItem.objects.filter(
                    date_closed__date__gte=date_from,
                    date_closed__date__lte=date_to,
                    current_status=WorkItem.STATUS_CLOSED,
                )
                .values("assignee__github_username")
                .annotate(value=Count("id"))
                .order_by("-value")
            ),
            "points_completed": list(
                WorkItem.objects.filter(
                    date_closed__date__gte=date_from,
                    date_closed__date__lte=date_to,
                    current_status=WorkItem.STATUS_CLOSED,
                )
                .values("assignee__github_username")
                .annotate(value=Sum("estimate_points"))
                .order_by("-value")
            ),
            "commits": list(
                Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to)
                .values("author__github_username")
                .annotate(value=Count("id"))
                .order_by("-value")
            ),
            "prs_merged": list(
                PullRequest.objects.filter(merged_at__date__gte=date_from, merged_at__date__lte=date_to)
                .values("author__github_username")
                .annotate(value=Count("id"), avg_merge_hours=Avg("time_to_merge_hours"))
                .order_by("-value")
            ),
            "reviews": list(
                ReviewEvent.objects.filter(submitted_at__date__gte=date_from, submitted_at__date__lte=date_to)
                .values("reviewer__github_username")
                .annotate(value=Count("id"))
                .order_by("-value")
            ),
        }
