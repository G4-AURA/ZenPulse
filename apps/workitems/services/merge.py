from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.core.date_helpers import hours_between
from apps.workitems.models import Developer, SourceConflict, WorkItem
from apps.workitems.services.history import record_work_item_history_if_changed
from apps.workitems.services.matching import (
    derive_canonical_key,
    derive_excel_identifier,
    find_work_item,
    normalize_title,
)


class WorkItemMergeService:
    """
    Canonical merge with strict source ownership.

    ZenHub owns sprint/workflow/pipeline/estimate/blocked.
    GitHub owns issue metadata and PR/commit/review entities.
    Excel owns selected planning fields only.
    """

    @transaction.atomic
    def merge_work_item(
        self,
        zenhub_issue: dict[str, Any] | None = None,
        github_issue: dict[str, Any] | None = None,
        excel_data: dict[str, Any] | None = None,
    ) -> WorkItem:
        github_issue_number = github_issue.get("number") if github_issue else None
        zenhub_issue_id = str(zenhub_issue.get("id")) if zenhub_issue and zenhub_issue.get("id") else None
        excel_task_id = derive_excel_identifier(excel_data)

        instance = find_work_item(
            github_issue_number=github_issue_number,
            zenhub_issue_id=zenhub_issue_id,
            excel_task_id=excel_task_id,
        )
        if not instance:
            instance = WorkItem(
                canonical_key=derive_canonical_key(
                    github_issue_number=github_issue_number,
                    zenhub_issue_id=zenhub_issue_id,
                    excel_task_id=excel_task_id,
                ),
                external_title=(github_issue or zenhub_issue or excel_data or {}).get("title")
                or (excel_data or {}).get("task_name")
                or "Untitled",
                normalized_title=normalize_title(
                    (github_issue or zenhub_issue or excel_data or {}).get("title")
                    or (excel_data or {}).get("task_name")
                ),
            )

        if github_issue:
            self._apply_github_fields(instance, github_issue)
        if zenhub_issue:
            self._apply_zenhub_fields(instance, zenhub_issue)
        if excel_data:
            self._apply_excel_fields(instance, excel_data)

        instance.is_unassigned = instance.assignee_id is None
        if instance.date_created and instance.date_closed:
            instance.lead_time_hours = Decimal(str(hours_between(instance.date_created, instance.date_closed)))

        instance.source_last_synced_at = timezone.now()
        instance.save()
        record_work_item_history_if_changed(instance, source=WorkItemHistorySourceResolver.resolve(zenhub_issue, github_issue, excel_data))
        return instance

    def _apply_github_fields(self, instance: WorkItem, github_issue: dict[str, Any]) -> None:
        instance.github_issue_number = github_issue.get("number")
        instance.github_node_id = github_issue.get("node_id")
        instance.external_title = github_issue.get("title") or instance.external_title
        instance.normalized_title = normalize_title(instance.external_title)
        instance.current_status = self._map_github_state(github_issue.get("state"))

        created_at = self._parse_dt(github_issue.get("created_at"))
        closed_at = self._parse_dt(github_issue.get("closed_at"))
        if created_at:
            instance.date_created = created_at
        if closed_at:
            instance.date_closed = closed_at

        assignee_data = github_issue.get("assignee")
        if assignee_data and assignee_data.get("login"):
            instance.assignee = self._get_or_create_developer(assignee_data.get("login"))

    def _apply_zenhub_fields(self, instance: WorkItem, zenhub_issue: dict[str, Any]) -> None:
        instance.zenhub_issue_id = str(zenhub_issue.get("id")) if zenhub_issue.get("id") else instance.zenhub_issue_id

        if zenhub_issue.get("pipeline"):
            pipeline_name = zenhub_issue.get("pipeline", {}).get("name")
            if pipeline_name:
                instance.pipeline_name = pipeline_name

        if zenhub_issue.get("estimate") is not None:
            points = zenhub_issue.get("estimate")
            try:
                instance.estimate_points = Decimal(str(points))
            except Exception:
                pass

        labels = zenhub_issue.get("labels") or []
        blocked = any(str(label).strip().upper() == "BLOCKED" for label in labels)
        instance.is_blocked = blocked
        instance.blocked_reason = "ZenHub BLOCKED label" if blocked else ""

        status = zenhub_issue.get("state") or zenhub_issue.get("status")
        if status:
            instance.current_status = self._map_zenhub_status(status)

    def _apply_excel_fields(self, instance: WorkItem, excel_data: dict[str, Any]) -> None:
        instance.excel_date_assigned = excel_data.get("date_assigned")
        instance.excel_deadline = excel_data.get("deadline")
        instance.excel_estimated_hours = excel_data.get("estimated_time_h")
        instance.excel_actual_hours = excel_data.get("actual_time_h")
        instance.excel_delay_days = excel_data.get("delay_days")
        instance.excel_delayed_flag = excel_data.get("delayed_flag")
        instance.excel_notes = excel_data.get("notes")

        start_date = excel_data.get("start_date")
        end_date = excel_data.get("end_date")
        if start_date:
            instance.date_started = timezone.make_aware(datetime.combine(start_date, datetime.min.time()))
        if end_date:
            instance.date_closed = timezone.make_aware(datetime.combine(end_date, datetime.min.time()))

        if instance.date_started and instance.date_closed:
            cycle = hours_between(instance.date_started, instance.date_closed)
            if cycle is not None:
                instance.cycle_time_hours = Decimal(str(cycle))
                instance.cycle_time_methodology = "excel_start_to_end"

    def detect_conflicts(
        self,
        work_item: WorkItem,
        zenhub_issue: dict[str, Any] | None,
        github_issue: dict[str, Any] | None,
        excel_data: dict[str, Any] | None,
    ) -> None:
        if zenhub_issue and github_issue:
            gh_state = self._map_github_state(github_issue.get("state"))
            zh_state = self._map_zenhub_status(zenhub_issue.get("state") or zenhub_issue.get("status"))
            if gh_state and zh_state and gh_state != zh_state:
                SourceConflict.objects.create(
                    work_item=work_item,
                    field_name="status",
                    zenhub_value=zh_state,
                    github_value=gh_state,
                    excel_value=None,
                    detected_at=timezone.now(),
                )

        if excel_data and github_issue:
            excel_title = (excel_data.get("task_name") or "").strip()
            gh_title = (github_issue.get("title") or "").strip()
            if excel_title and gh_title and normalize_title(excel_title) != normalize_title(gh_title):
                SourceConflict.objects.create(
                    work_item=work_item,
                    field_name="title",
                    zenhub_value=(zenhub_issue or {}).get("title") if zenhub_issue else None,
                    github_value=gh_title,
                    excel_value=excel_title,
                    detected_at=timezone.now(),
                )

    @staticmethod
    def _get_or_create_developer(username: str) -> Developer:
        instance, _ = Developer.objects.get_or_create(github_username=username)
        return instance

    @staticmethod
    def _parse_dt(value: str | None):
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    @staticmethod
    def _map_github_state(value: str | None) -> str:
        if not value:
            return WorkItem.STATUS_UNKNOWN
        lowered = value.lower()
        if lowered == "open":
            return WorkItem.STATUS_OPEN
        if lowered == "closed":
            return WorkItem.STATUS_CLOSED
        return WorkItem.STATUS_UNKNOWN

    @staticmethod
    def _map_zenhub_status(value: str | None) -> str:
        if not value:
            return WorkItem.STATUS_UNKNOWN
        lowered = value.lower()
        if lowered in {"closed", "done"}:
            return WorkItem.STATUS_CLOSED
        if lowered in {"in_progress", "in progress", "progress"}:
            return WorkItem.STATUS_IN_PROGRESS
        if lowered in {"open", "todo", "new"}:
            return WorkItem.STATUS_OPEN
        return WorkItem.STATUS_UNKNOWN


class WorkItemHistorySourceResolver:
    @staticmethod
    def resolve(
        zenhub_issue: dict[str, Any] | None,
        github_issue: dict[str, Any] | None,
        excel_data: dict[str, Any] | None,
    ) -> str:
        if zenhub_issue:
            return "zenhub"
        if github_issue:
            return "github"
        if excel_data:
            return "excel"
        return "github"
