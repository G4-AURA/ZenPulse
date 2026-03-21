from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from django.utils import timezone

from apps.analytics.services.snapshots import SnapshotService
from apps.core.date_helpers import hours_between
from apps.core.json_utils import to_jsonable
from apps.integrations.clients.github import GitHubClient
from apps.sync.models import RawApiPayload, SyncRun
from apps.workitems.models import Commit, Developer, PullRequest, ReviewEvent, Sprint, WorkItem, WorkItemSprint
from apps.workitems.services.merge import WorkItemMergeService

logger = logging.getLogger(__name__)


class SyncOrchestrator:
    def __init__(self) -> None:
        self.merge_service = WorkItemMergeService()
        self.snapshot_service = SnapshotService()

    def run(self) -> SyncRun:
        sync_run = SyncRun.objects.create(status=SyncRun.STATUS_RUNNING, started_at=timezone.now(), counts_json={})
        counts: dict[str, int] = {
            "github_issues": 0,
            "github_prs": 0,
            "github_commits": 0,
            "github_reviews": 0,
        }
        error_messages: list[str] = []
        github_data: dict[str, Any] = {}

        try:
            github_data = self._sync_github(sync_run)
            sync_run.github_ok = True
            counts["github_issues"] = len(github_data.get("issues", []))
            counts["github_prs"] = len(github_data.get("pull_requests", []))
            counts["github_commits"] = len(github_data.get("commits", []))
            counts["github_reviews"] = github_data.get("reviews_count", 0)
        except Exception as exc:  # pragma: no cover - defensive path
            logger.exception("GitHub sync failed")
            error_messages.append(f"GitHub sync failed: {exc}")
            sync_run.github_ok = False

        if sync_run.github_ok:
            try:
                self._merge_canonical_records(github_data)
            except Exception as exc:  # pragma: no cover - defensive path
                logger.exception("Canonical merge failed")
                error_messages.append(f"Canonical merge failed: {exc}")

            try:
                project_snapshot, dev_count = self.snapshot_service.create_or_update_today_snapshots()
                counts["project_snapshot_id"] = project_snapshot.id
                counts["developer_snapshots"] = dev_count
            except Exception as exc:  # pragma: no cover - defensive path
                logger.exception("Snapshot generation failed")
                error_messages.append(f"Snapshot generation failed: {exc}")

        sync_run.finished_at = timezone.now()
        sync_run.counts_json = counts
        sync_run.zenhub_ok = False
        sync_run.excel_ok = False

        if sync_run.github_ok and not error_messages:
            sync_run.status = SyncRun.STATUS_SUCCESS
        elif sync_run.github_ok:
            sync_run.status = SyncRun.STATUS_PARTIAL
        else:
            sync_run.status = SyncRun.STATUS_FAILED

        sync_run.error_log = "\n".join(error_messages) if error_messages else ""
        sync_run.notes = "Manual sync completed using GitHub as the only data source."
        sync_run.save(
            update_fields=[
                "zenhub_ok",
                "github_ok",
                "excel_ok",
                "finished_at",
                "status",
                "counts_json",
                "error_log",
                "notes",
                "updated_at",
            ]
        )
        return sync_run

    def _sync_github(self, sync_run: SyncRun) -> dict[str, Any]:
        client = GitHubClient()
        metadata = client.get_repository_metadata()
        issues = client.list_issues(state="all")
        pull_requests = client.list_pull_requests(state="all")
        commits_branch = PullRequest.BRANCH_DEVELOP
        commits = self._safe_list_commits(client, PullRequest.BRANCH_DEVELOP)
        commits_main = self._safe_list_commits(client, PullRequest.BRANCH_MAIN)
        if not commits:
            # Fallback for repositories where `develop` does not exist.
            commits_branch = self._normalize_branch_name(str(metadata.get("default_branch") or PullRequest.BRANCH_MAIN))
            commits = self._safe_list_commits(client, commits_branch)
        if not commits_main:
            fallback_main_branch = self._normalize_branch_name(str(metadata.get("default_branch") or PullRequest.BRANCH_MAIN))
            commits_main = self._safe_list_commits(client, fallback_main_branch)
        issue_estimates: dict[int, float] = {}

        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_GITHUB,
            endpoint_or_query_name="repo_metadata",
            external_id=str(metadata.get("id")),
            payload_json=to_jsonable(metadata),
        )
        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_GITHUB,
            endpoint_or_query_name="issues",
            payload_json=to_jsonable(issues),
        )
        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_GITHUB,
            endpoint_or_query_name="pull_requests",
            payload_json=to_jsonable(pull_requests),
        )
        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_GITHUB,
            endpoint_or_query_name="commits",
            payload_json=to_jsonable(commits),
        )
        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_GITHUB,
            endpoint_or_query_name="commits_main",
            payload_json=to_jsonable(commits_main),
        )

        try:
            issue_estimates = client.fetch_issue_project_estimates()
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_GITHUB,
                endpoint_or_query_name="issue_project_estimates",
                payload_json=to_jsonable(issue_estimates),
            )
        except Exception as exc:  # pragma: no cover - defensive path
            logger.warning("Project estimate extraction skipped: %s", exc)

        review_count = 0
        reviews_by_pr: dict[int, list[dict[str, Any]]] = {}
        for pr in pull_requests:
            pr_number = pr.get("number")
            if not pr_number:
                continue
            reviews = client.list_pull_request_reviews(pr_number)
            reviews_by_pr[int(pr_number)] = reviews
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_GITHUB,
                endpoint_or_query_name="pull_request_reviews",
                external_id=str(pr_number),
                payload_json=to_jsonable(reviews),
            )
            review_count += len(reviews)

        return {
            "metadata": metadata,
            "issues": issues,
            "pull_requests": pull_requests,
            "commits": commits,
            "commits_branch": commits_branch,
            "commits_main": commits_main,
            "reviews_count": review_count,
            "reviews_by_pr": reviews_by_pr,
            "issue_estimates": issue_estimates,
        }

    def _merge_canonical_records(self, github_data: dict[str, Any]) -> None:
        github_issue_items = [item for item in github_data.get("issues", []) if not item.get("pull_request")]
        issue_estimates: dict[int, float] = github_data.get("issue_estimates", {})
        work_items_by_issue_number = {
            item.github_issue_number: item
            for item in self._merge_github_issues(github_issue_items, issue_estimates)
            if item.github_issue_number is not None
        }

        self._merge_pull_requests(
            github_data.get("pull_requests", []),
            github_data.get("reviews_by_pr", {}),
            work_items_by_issue_number,
        )
        self._merge_commits(
            github_data.get("commits", []),
            work_items_by_issue_number,
            branch=str(github_data.get("commits_branch") or PullRequest.BRANCH_DEVELOP).lower(),
        )
        self._merge_commits(github_data.get("commits_main", []), work_items_by_issue_number, branch=PullRequest.BRANCH_MAIN)

    def _merge_github_issues(self, issues: list[dict[str, Any]], issue_estimates: dict[int, float]) -> list[WorkItem]:
        merged_items: list[WorkItem] = []
        for issue in issues:
            enriched_issue = dict(issue)
            issue_number = issue.get("number")
            if issue_number is not None and int(issue_number) in issue_estimates:
                enriched_issue["_derived_estimate_points"] = issue_estimates[int(issue_number)]
            item = self.merge_service.merge_work_item(github_issue=enriched_issue)
            sprint = self._get_or_create_sprint_from_milestone(issue.get("milestone"))
            if sprint:
                self._link_work_item_to_sprint(item, sprint)
            else:
                WorkItemSprint.objects.filter(work_item=item, is_primary=True).update(is_primary=False)
            merged_items.append(item)
        return merged_items

    def _get_or_create_sprint_from_milestone(self, milestone_payload: dict[str, Any] | None) -> Sprint | None:
        if not milestone_payload:
            return None
        milestone_id = milestone_payload.get("id")
        if not milestone_id:
            return None

        title = str(milestone_payload.get("title") or "").strip() or f"Milestone {milestone_id}"
        created_at = self._parse_dt(milestone_payload.get("created_at"))
        due_on = self._parse_dt(milestone_payload.get("due_on"))
        today = timezone.localdate()

        start_date = created_at.date() if created_at else (due_on.date() - timedelta(days=14) if due_on else today - timedelta(days=14))
        end_date = due_on.date() if due_on else today + timedelta(days=14)
        if end_date < start_date:
            end_date = start_date

        state = str(milestone_payload.get("state") or "").lower()
        is_active = state == "open" and start_date <= today <= end_date

        sprint, _ = Sprint.objects.update_or_create(
            external_source=Sprint.SOURCE_MANUAL,
            external_id=f"gh-milestone:{milestone_id}",
            defaults={
                "name": title,
                "start_date": start_date,
                "end_date": end_date,
                "is_active": is_active,
                "notes": "Auto-synced from GitHub milestone.",
            },
        )
        return sprint

    @staticmethod
    def _link_work_item_to_sprint(work_item: WorkItem, sprint: Sprint) -> None:
        WorkItemSprint.objects.filter(work_item=work_item, is_primary=True).exclude(sprint=sprint).update(is_primary=False)
        WorkItemSprint.objects.update_or_create(
            work_item=work_item,
            sprint=sprint,
            defaults={"is_primary": True},
        )

    def _merge_pull_requests(
        self,
        pull_requests: list[dict[str, Any]],
        reviews_by_pr: dict[int, list[dict[str, Any]]],
        work_items_by_issue_number: dict[int, WorkItem],
    ) -> None:
        for payload in pull_requests:
            if not payload.get("number"):
                continue
            author = self._get_or_create_developer_from_payload(payload.get("user"))
            pr, _ = PullRequest.objects.update_or_create(
                github_pr_number=payload.get("number"),
                defaults={
                    "github_node_id": payload.get("node_id") or f"node-{payload.get('number')}",
                    "title": payload.get("title") or "",
                    "base_branch": self._normalize_branch_name(str(((payload.get("base") or {}).get("ref") or PullRequest.BRANCH_MAIN))),
                    "author": author,
                    "state": payload.get("state") or "unknown",
                    "created_at_github": self._parse_dt(payload.get("created_at")) or timezone.now(),
                    "merged_at": self._parse_dt(payload.get("merged_at")),
                    "closed_at": self._parse_dt(payload.get("closed_at")),
                    "time_to_merge_hours": self._time_to_merge_hours(payload.get("created_at"), payload.get("merged_at")),
                    "additions": payload.get("additions"),
                    "deletions": payload.get("deletions"),
                    "changed_files": payload.get("changed_files"),
                },
            )

            linked_issue_number = self._extract_issue_number(pr.title)
            if linked_issue_number:
                linked_work_item = work_items_by_issue_number.get(linked_issue_number)
                if not linked_work_item:
                    linked_work_item = self.merge_service.merge_work_item(
                        github_issue={
                            "number": linked_issue_number,
                            "title": pr.title,
                            "state": "open",
                            "assignee": payload.get("user"),
                            "labels": [],
                        }
                    )
                    work_items_by_issue_number[linked_issue_number] = linked_work_item

                if pr.linked_work_item_id != linked_work_item.id:
                    pr.linked_work_item = linked_work_item
                    pr.save(update_fields=["linked_work_item", "updated_at"])

            reviews = reviews_by_pr.get(int(payload.get("number")), [])
            for review_payload in reviews:
                if not review_payload.get("id"):
                    continue
                reviewer = self._get_or_create_developer_from_payload(review_payload.get("user"))
                ReviewEvent.objects.update_or_create(
                    github_review_id=review_payload.get("id"),
                    defaults={
                        "pull_request": pr,
                        "reviewer": reviewer,
                        "state": review_payload.get("state") or "COMMENTED",
                        "submitted_at": self._parse_dt(review_payload.get("submitted_at")) or timezone.now(),
                        "review_comment_count": int(review_payload.get("comments") or 0),
                    },
                )

    def _merge_commits(
        self,
        commits: list[dict[str, Any]],
        work_items_by_issue_number: dict[int, WorkItem],
        branch: str,
    ) -> None:
        for payload in commits:
            if not payload.get("sha"):
                continue
            commit_data = payload.get("commit", {})
            author_payload = payload.get("author")
            author = self._get_or_create_developer_from_payload(author_payload)
            message = commit_data.get("message") or ""
            issue_number = self._extract_issue_number(message)
            linked_work_item = work_items_by_issue_number.get(issue_number) if issue_number else None
            committed_at = self._parse_dt(commit_data.get("author", {}).get("date")) or timezone.now()

            commit, created = Commit.objects.get_or_create(
                sha=payload.get("sha"),
                defaults={
                    "author": author,
                    "message": message,
                    "committed_at": committed_at,
                    "linked_work_item": linked_work_item,
                    "is_on_main_branch": self._normalize_branch_name(branch) == PullRequest.BRANCH_MAIN,
                    "is_on_develop_branch": self._normalize_branch_name(branch) == PullRequest.BRANCH_DEVELOP,
                },
            )
            update_fields: list[str] = []
            if not created:
                if commit.author_id != (author.id if author else None):
                    commit.author = author
                    update_fields.append("author")
                if commit.message != message:
                    commit.message = message
                    update_fields.append("message")
                if commit.committed_at != committed_at:
                    commit.committed_at = committed_at
                    update_fields.append("committed_at")
                if commit.linked_work_item_id != (linked_work_item.id if linked_work_item else None):
                    commit.linked_work_item = linked_work_item
                    update_fields.append("linked_work_item")
                normalized_branch = self._normalize_branch_name(branch)
                if normalized_branch == PullRequest.BRANCH_MAIN and not commit.is_on_main_branch:
                    commit.is_on_main_branch = True
                    update_fields.append("is_on_main_branch")
                if normalized_branch == PullRequest.BRANCH_DEVELOP and not commit.is_on_develop_branch:
                    commit.is_on_develop_branch = True
                    update_fields.append("is_on_develop_branch")
                if update_fields:
                    update_fields.append("updated_at")
                    commit.save(update_fields=update_fields)

            if linked_work_item:
                self._update_started_date_from_commit(linked_work_item, committed_at)

    @staticmethod
    def _safe_list_commits(client: GitHubClient, branch: str) -> list[dict[str, Any]]:
        try:
            return client.list_commits(sha=branch)
        except Exception as exc:  # pragma: no cover - defensive path
            logger.warning("Commit sync skipped for branch %s: %s", branch, exc)
            return []

    @staticmethod
    def _normalize_branch_name(branch: str | None) -> str:
        value = str(branch or "").strip().lower()
        if value in {PullRequest.BRANCH_MAIN, "master"}:
            return PullRequest.BRANCH_MAIN
        if value in {PullRequest.BRANCH_DEVELOP, "dev"}:
            return PullRequest.BRANCH_DEVELOP
        return PullRequest.BRANCH_MAIN

    def _update_started_date_from_commit(self, work_item: WorkItem, committed_at: datetime) -> None:
        if work_item.date_started and work_item.date_started <= committed_at:
            return

        work_item.date_started = committed_at
        if work_item.date_closed:
            cycle = hours_between(work_item.date_started, work_item.date_closed)
            if cycle is not None:
                work_item.cycle_time_hours = Decimal(str(cycle))
                work_item.cycle_time_methodology = "github_first_commit_to_closed"

        work_item.save(update_fields=["date_started", "cycle_time_hours", "cycle_time_methodology", "updated_at"])

    @staticmethod
    def _extract_issue_number(text: str | None) -> int | None:
        if not text:
            return None
        match = re.search(r"#(\d+)", text)
        if not match:
            return None
        return int(match.group(1))

    @staticmethod
    def _parse_dt(value: str | None):
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    @staticmethod
    def _time_to_merge_hours(created_at: str | None, merged_at: str | None) -> Decimal | None:
        if not created_at or not merged_at:
            return None
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        merged = datetime.fromisoformat(merged_at.replace("Z", "+00:00"))
        hours = (merged - created).total_seconds() / 3600.0
        return Decimal(str(round(hours, 2)))

    @staticmethod
    def _get_or_create_developer_from_payload(user_payload: dict[str, Any] | None) -> Developer | None:
        if not user_payload or not user_payload.get("login"):
            return None
        username = user_payload.get("login")
        instance, _ = Developer.objects.get_or_create(github_username=username)
        return instance
