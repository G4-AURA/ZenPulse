from __future__ import annotations

from datetime import date

from django.db.models import Avg, Count, Sum

from apps.workitems.models import Commit, PullRequest, ReviewEvent, Sprint, WorkItem


class RankingService:
    def build_rankings(
        self,
        date_from: date,
        date_to: date,
        sprint: Sprint | None = None,
        branch: str = PullRequest.BRANCH_DEVELOP,
    ) -> dict[str, list[dict]]:
        branch_name = self._normalize_branch(branch)
        closed_items = WorkItem.objects.filter(
            date_closed__date__gte=date_from,
            date_closed__date__lte=date_to,
            current_status=WorkItem.STATUS_CLOSED,
        )
        points_scope = closed_items
        commits_scope = self._filter_commits_by_branch(
            Commit.objects.filter(committed_at__date__gte=date_from, committed_at__date__lte=date_to),
            branch_name,
        )
        prs_scope = PullRequest.objects.filter(
            merged_at__date__gte=date_from,
            merged_at__date__lte=date_to,
            base_branch=branch_name,
        )
        reviews_scope = ReviewEvent.objects.filter(
            submitted_at__date__gte=date_from,
            submitted_at__date__lte=date_to,
            pull_request__base_branch=branch_name,
        )
        if sprint:
            sprint_items = WorkItem.objects.filter(workitem_sprints__sprint=sprint)
            closed_items = sprint_items.filter(
                date_closed__date__gte=date_from,
                date_closed__date__lte=date_to,
                current_status=WorkItem.STATUS_CLOSED,
            )
            # In sprint mode, show estimated points for all scoped sprint items,
            # not only closed ones, so planning effort is visible as soon as estimates exist.
            points_scope = sprint_items
            sprint_commits_scope = self._filter_commits_by_branch(
                Commit.objects.filter(linked_work_item__workitem_sprints__sprint=sprint),
                branch_name,
            )
            commits_scope = sprint_commits_scope if sprint_commits_scope.exists() else commits_scope
            sprint_prs_scope = PullRequest.objects.filter(
                linked_work_item__workitem_sprints__sprint=sprint,
                merged_at__isnull=False,
                base_branch=branch_name,
            )
            prs_scope = sprint_prs_scope if sprint_prs_scope.exists() else prs_scope
            sprint_reviews_scope = ReviewEvent.objects.filter(pull_request__in=sprint_prs_scope)
            reviews_scope = sprint_reviews_scope if sprint_reviews_scope.exists() else reviews_scope

        return {
            "tasks_closed": list(
                closed_items
                .values("assignee__github_username")
                .annotate(value=Count("id"))
                .order_by("-value")
            ),
            "points_completed": list(
                points_scope.filter(estimate_points__isnull=False)
                .values("assignee__github_username")
                .annotate(value=Sum("estimate_points"))
                .order_by("-value")
            ),
            "commits": list(
                commits_scope
                .values("author__github_username")
                .annotate(value=Count("id", distinct=True))
                .order_by("-value")
            ),
            "prs_merged": list(
                prs_scope
                .values("author__github_username")
                .annotate(value=Count("id", distinct=True), avg_merge_hours=Avg("time_to_merge_hours"))
                .order_by("-value")
            ),
            "reviews": list(
                reviews_scope
                .values("reviewer__github_username")
                .annotate(value=Count("id", distinct=True))
                .order_by("-value")
            ),
        }

    @staticmethod
    def _normalize_branch(branch: str | None) -> str:
        if branch == PullRequest.BRANCH_MAIN:
            return PullRequest.BRANCH_MAIN
        return PullRequest.BRANCH_DEVELOP

    @staticmethod
    def _filter_commits_by_branch(queryset, branch: str):
        if branch == PullRequest.BRANCH_MAIN:
            return queryset.filter(is_on_main_branch=True)
        return queryset.filter(is_on_develop_branch=True)
