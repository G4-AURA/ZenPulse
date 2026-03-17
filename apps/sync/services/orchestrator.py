from __future__ import annotations

import logging
import re
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.core.json_utils import to_jsonable
from apps.analytics.services.snapshots import SnapshotService
from apps.integrations.clients.github import GitHubClient
from apps.integrations.clients.zenhub import ZenHubClient
from apps.integrations.excel.importer import ExcelImporter
from apps.sync.models import RawApiPayload, SyncRun
from apps.workitems.models import Developer, ExcelImportRow, PullRequest, RepositoryConfig, ReviewEvent
from apps.workitems.services.merge import WorkItemMergeService
from apps.workitems.services.matching import cautious_excel_issue_match

logger = logging.getLogger(__name__)


class SyncOrchestrator:
    def __init__(self) -> None:
        self.merge_service = WorkItemMergeService()
        self.snapshot_service = SnapshotService()

    def run(self) -> SyncRun:
        sync_run = SyncRun.objects.create(status=SyncRun.STATUS_RUNNING, started_at=timezone.now(), counts_json={})
        counts: dict[str, int] = {
            "zenhub_payloads": 0,
            "github_issues": 0,
            "github_prs": 0,
            "github_commits": 0,
            "github_reviews": 0,
            "excel_rows": 0,
            "excel_warnings": 0,
        }
        error_messages: list[str] = []

        zenhub_data: dict[str, Any] = {}
        github_data: dict[str, Any] = {}
        excel_rows: list[dict[str, Any]] = []

        try:
            zenhub_data = self._sync_zenhub(sync_run)
            sync_run.zenhub_ok = True
            counts["zenhub_payloads"] = len(zenhub_data.get("payloads", []))
        except Exception as exc:  # pragma: no cover - defensive path
            logger.exception("ZenHub sync failed")
            error_messages.append(f"ZenHub sync failed: {exc}")
            sync_run.zenhub_ok = False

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

        try:
            excel_rows, warnings = self._sync_excel(sync_run)
            sync_run.excel_ok = True
            counts["excel_rows"] = len(excel_rows)
            counts["excel_warnings"] = len(warnings)
        except Exception as exc:  # pragma: no cover - defensive path
            logger.exception("Excel import failed")
            error_messages.append(f"Excel import failed: {exc}")
            sync_run.excel_ok = False

        # Merge canonical records. This section keeps partial-source resilience.
        try:
            self._merge_canonical_records(sync_run, zenhub_data, github_data, excel_rows)
        except Exception as exc:  # pragma: no cover - defensive path
            logger.exception("Canonical merge failed")
            error_messages.append(f"Canonical merge failed: {exc}")

        # Always create/update snapshots if at least one source succeeded.
        if sync_run.zenhub_ok or sync_run.github_ok or sync_run.excel_ok:
            try:
                project_snapshot, dev_count = self.snapshot_service.create_or_update_today_snapshots()
                counts["project_snapshot_id"] = project_snapshot.id
                counts["developer_snapshots"] = dev_count
            except Exception as exc:  # pragma: no cover - defensive path
                logger.exception("Snapshot generation failed")
                error_messages.append(f"Snapshot generation failed: {exc}")

        sync_run.finished_at = timezone.now()
        sync_run.counts_json = counts

        if error_messages and (sync_run.zenhub_ok or sync_run.github_ok or sync_run.excel_ok):
            sync_run.status = SyncRun.STATUS_PARTIAL
        elif error_messages:
            sync_run.status = SyncRun.STATUS_FAILED
        else:
            sync_run.status = SyncRun.STATUS_SUCCESS

        sync_run.error_log = "\n".join(error_messages) if error_messages else ""
        sync_run.notes = "Manual sync completed through orchestrator."
        sync_run.save(update_fields=[
            "zenhub_ok",
            "github_ok",
            "excel_ok",
            "finished_at",
            "status",
            "counts_json",
            "error_log",
            "notes",
            "updated_at",
        ])
        return sync_run

    def _sync_zenhub(self, sync_run: SyncRun) -> dict[str, Any]:
        repo_config = RepositoryConfig.objects.filter(is_active=True).first()
        if not repo_config or not repo_config.zenhub_workspace_id:
            raise ValueError("Active RepositoryConfig with zenhub_workspace_id is required.")

        client = ZenHubClient()
        workspace_snapshot = client.fetch_workspace_snapshot(
            workspace_id=repo_config.zenhub_workspace_id,
            board_id=repo_config.zenhub_board_id,
        )
        RawApiPayload.objects.create(
            sync_run=sync_run,
            source=RawApiPayload.SOURCE_ZENHUB,
            endpoint_or_query_name="WorkspaceSnapshot",
            external_id=str(repo_config.zenhub_board_id),
            payload_json=to_jsonable(workspace_snapshot),
        )

        # Placeholder for additional issue-level queries as schema is validated in environment.
        return {"payloads": [workspace_snapshot], "issues": []}

    def _sync_github(self, sync_run: SyncRun) -> dict[str, Any]:
        client = GitHubClient()
        metadata = client.get_repository_metadata()
        issues = client.list_issues(state="all")
        pull_requests = client.list_pull_requests(state="all")
        commits = client.list_commits()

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
            "reviews_count": review_count,
            "reviews_by_pr": reviews_by_pr,
        }

    def _sync_excel(self, sync_run: SyncRun) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if not settings.EXCEL_MASTER_PATH:
            raise ValueError("EXCEL_MASTER_PATH is not configured.")

        importer = ExcelImporter(settings.EXCEL_MASTER_PATH)
        rows, warnings = importer.normalize_rows()
        normalized_rows = [asdict(row) for row in rows]

        for row in normalized_rows:
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_EXCEL,
                endpoint_or_query_name="excel_row",
                external_id=str(row.get("task_id") or ""),
                payload_json=to_jsonable(row),
            )

        for warning in warnings:
            RawApiPayload.objects.create(
                sync_run=sync_run,
                source=RawApiPayload.SOURCE_EXCEL,
                endpoint_or_query_name="excel_warning",
                external_id=str(warning.get("row_index")),
                payload_json=to_jsonable(warning),
            )

        return normalized_rows, warnings

    def _merge_canonical_records(
        self,
        sync_run: SyncRun,
        zenhub_data: dict[str, Any],
        github_data: dict[str, Any],
        excel_rows: list[dict[str, Any]],
    ) -> None:
        github_issue_items = [item for item in github_data.get("issues", []) if not item.get("pull_request")]
        work_items_by_issue_number = {
            item.github_issue_number: item
            for item in self._merge_github_issues(github_issue_items)
            if item.github_issue_number is not None
        }

        self._merge_pull_requests(github_data.get("pull_requests", []), github_data.get("reviews_by_pr", {}))
        self._merge_commits(github_data.get("commits", []), work_items_by_issue_number)

        for row in excel_rows:
            task_id = str(row.get("task_id") or "")
            matched = cautious_excel_issue_match(task_id, work_items_by_issue_number)
            if matched:
                item = self.merge_service.merge_work_item(excel_data=row)
                self.merge_service.detect_conflicts(
                    item,
                    zenhub_issue=None,
                    github_issue={"state": matched.current_status, "title": matched.external_title},
                    excel_data=row,
                )
                ExcelImportRow.objects.create(
                    sync_run=sync_run,
                    task_id_raw=task_id,
                    task_name_raw=str(row.get("task_name") or ""),
                    responsible_raw=str(row.get("responsible") or ""),
                    matched_work_item=item,
                    import_status=ExcelImportRow.STATUS_MATCHED,
                    normalized_payload_json=to_jsonable(row),
                )
            else:
                item = self.merge_service.merge_work_item(excel_data=row)
                ExcelImportRow.objects.create(
                    sync_run=sync_run,
                    task_id_raw=task_id,
                    task_name_raw=str(row.get("task_name") or ""),
                    responsible_raw=str(row.get("responsible") or ""),
                    matched_work_item=item if item.canonical_key.startswith("xl:") else None,
                    import_status=ExcelImportRow.STATUS_UNMATCHED,
                    warning_message="Task ID did not match a known GitHub issue number; linked cautiously.",
                    normalized_payload_json=to_jsonable(row),
                )

        for zenhub_issue in zenhub_data.get("issues", []):
            self.merge_service.merge_work_item(zenhub_issue=zenhub_issue)

    def _merge_github_issues(self, issues: list[dict[str, Any]]):
        merged_items = []
        for issue in issues:
            item = self.merge_service.merge_work_item(github_issue=issue)
            merged_items.append(item)
        return merged_items

    def _merge_pull_requests(
        self,
        pull_requests: list[dict[str, Any]],
        reviews_by_pr: dict[int, list[dict[str, Any]]],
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
                pr.linked_work_item = self.merge_service.merge_work_item(
                    github_issue={
                        "number": linked_issue_number,
                        "title": pr.title,
                        "state": "open",
                    }
                )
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

    def _merge_commits(self, commits: list[dict[str, Any]], work_items_by_issue_number: dict[int, Any]) -> None:
        from apps.workitems.models import Commit as CommitModel

        for payload in commits:
            if not payload.get("sha"):
                continue
            commit_data = payload.get("commit", {})
            author_payload = payload.get("author")
            author = self._get_or_create_developer_from_payload(author_payload)
            message = commit_data.get("message") or ""
            issue_number = self._extract_issue_number(message)
            linked_work_item = work_items_by_issue_number.get(issue_number) if issue_number else None

            CommitModel.objects.update_or_create(
                sha=payload.get("sha"),
                defaults={
                    "author": author,
                    "message": message,
                    "committed_at": self._parse_dt(commit_data.get("author", {}).get("date")) or timezone.now(),
                    "linked_work_item": linked_work_item,
                },
            )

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
