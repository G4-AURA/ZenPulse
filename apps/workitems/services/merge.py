from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.core.date_helpers import hours_between
from apps.workitems.models import Developer, WorkItem
from apps.workitems.services.history import record_work_item_history_if_changed
from apps.workitems.services.matching import (
    derive_canonical_key,
    find_work_item,
    normalize_title,
)


class WorkItemMergeService:
    """
    Canonical merge for GitHub-backed work items.
    """

    @transaction.atomic
    def merge_work_item(
        self,
        zenhub_issue: dict[str, Any] | None = None,
        github_issue: dict[str, Any] | None = None,
        excel_data: dict[str, Any] | None = None,
    ) -> WorkItem:
        if not github_issue:
            raise ValueError("GitHub issue payload is required for canonical merge.")
        github_issue_number = github_issue.get("number")

        instance = find_work_item(
            github_issue_number=github_issue_number,
        )
        if not instance:
            instance = WorkItem(
                canonical_key=derive_canonical_key(
                    github_issue_number=github_issue_number,
                ),
                external_title=(github_issue or {}).get("title") or "Untitled",
                normalized_title=normalize_title((github_issue or {}).get("title")),
            )

        self._apply_github_fields(instance, github_issue)

        instance.is_unassigned = instance.assignee_id is None
        if instance.date_created and instance.date_closed:
            instance.lead_time_hours = Decimal(str(hours_between(instance.date_created, instance.date_closed)))
            if instance.date_started:
                cycle = hours_between(instance.date_started, instance.date_closed)
                if cycle is not None:
                    instance.cycle_time_hours = Decimal(str(cycle))
                    instance.cycle_time_methodology = "github_first_commit_to_closed"
            else:
                cycle = hours_between(instance.date_created, instance.date_closed)
                if cycle is not None:
                    instance.cycle_time_hours = Decimal(str(cycle))
                    instance.cycle_time_methodology = "github_created_to_closed"
        else:
            instance.cycle_time_hours = None
            instance.cycle_time_methodology = None

        instance.source_last_synced_at = timezone.now()
        instance.save()
        record_work_item_history_if_changed(instance, source=WorkItemHistorySourceResolver.resolve(zenhub_issue, github_issue, excel_data))
        return instance

    def _apply_github_fields(self, instance: WorkItem, github_issue: dict[str, Any]) -> None:
        instance.github_issue_number = github_issue.get("number")
        instance.github_node_id = github_issue.get("node_id")
        instance.item_type = WorkItem.TYPE_ISSUE
        instance.external_title = github_issue.get("title") or instance.external_title
        instance.normalized_title = normalize_title(instance.external_title)
        labels = github_issue.get("labels") or []
        labels_lower = {self._extract_label_name(label).strip().lower() for label in labels if self._extract_label_name(label)}
        in_progress = any(name in {"in progress", "in-progress", "doing", "wip"} for name in labels_lower)
        instance.current_status = self._map_github_state(github_issue.get("state"), in_progress=in_progress)
        instance.is_blocked = any(name in {"blocked", "blocker", "on hold", "on-hold"} for name in labels_lower)
        instance.blocked_reason = "GitHub blocked label" if instance.is_blocked else ""

        derived_estimate = github_issue.get("_derived_estimate_points")
        estimate_points = None
        if derived_estimate is not None:
            try:
                estimate_points = Decimal(str(derived_estimate))
            except Exception:
                estimate_points = None
        if estimate_points is None:
            estimate_points = self._extract_estimate_points(labels)
        if estimate_points is None:
            estimate_points = self._extract_estimate_points_from_text(
                github_issue.get("title"),
                github_issue.get("body"),
            )
        instance.estimate_points = estimate_points

        created_at = self._parse_dt(github_issue.get("created_at"))
        closed_at = self._parse_dt(github_issue.get("closed_at"))
        if created_at:
            instance.date_created = created_at
        if closed_at:
            instance.date_closed = closed_at

        milestone = github_issue.get("milestone") or {}
        instance.pipeline_name = milestone.get("title") or None
        milestone_due = self._parse_dt(milestone.get("due_on"))
        instance.excel_deadline = milestone_due.date() if milestone_due else None

        assignee_data = github_issue.get("assignee")
        assignees = github_issue.get("assignees") or []
        selected_assignee = assignee_data
        if not selected_assignee and assignees:
            selected_assignee = assignees[0]
        if selected_assignee and selected_assignee.get("login"):
            instance.assignee = self._get_or_create_developer(selected_assignee.get("login"))
        else:
            instance.assignee = None

    def detect_conflicts(
        self,
        work_item: WorkItem,
        zenhub_issue: dict[str, Any] | None,
        github_issue: dict[str, Any] | None,
        excel_data: dict[str, Any] | None,
    ) -> None:
        # Single-source mode (GitHub only) intentionally suppresses cross-source conflicts.
        return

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
    def _map_github_state(value: str | None, in_progress: bool = False) -> str:
        if not value:
            return WorkItem.STATUS_UNKNOWN
        lowered = value.lower()
        if lowered == "open":
            if in_progress:
                return WorkItem.STATUS_IN_PROGRESS
            return WorkItem.STATUS_OPEN
        if lowered == "closed":
            return WorkItem.STATUS_CLOSED
        return WorkItem.STATUS_UNKNOWN

    @staticmethod
    def _extract_label_name(label: Any) -> str:
        if isinstance(label, dict):
            return str(label.get("name") or "")
        return str(label or "")

    @classmethod
    def _extract_estimate_points(cls, labels: list[Any]) -> Decimal | None:
        if not labels:
            return None
        patterns = [
            re.compile(r"(?:sp|story\s*points?|points?|estimate|est|size)\s*[:= -]\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"(?:sp|story\s*points?|points?|estimate|est|size)\s*/\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"^(\d+(?:\.\d+)?)\s*(?:sp|pts|points?)$", re.IGNORECASE),
            re.compile(r"^(?:sp|pts|points?)\s*(\d+(?:\.\d+)?)$", re.IGNORECASE),
            re.compile(r"^(\d+(?:\.\d+)?)$"),
        ]
        for label in labels:
            name = cls._extract_label_name(label).strip()
            if not name:
                continue
            for pattern in patterns:
                match = pattern.search(name)
                if match:
                    try:
                        return Decimal(match.group(1))
                    except Exception:
                        continue
        return None

    @staticmethod
    def _extract_estimate_points_from_text(title: str | None, body: str | None) -> Decimal | None:
        text = f"{title or ''}\n{body or ''}"
        patterns = [
            re.compile(r"(?:story\s*points?|points?|estimate|estimaci[oó]n|sp|size)\s*[:=/ -]\s*(\d+(?:\.\d+)?)", re.IGNORECASE),
            re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:sp|pts|points?)\b", re.IGNORECASE),
        ]
        for pattern in patterns:
            match = pattern.search(text)
            if match:
                try:
                    return Decimal(match.group(1))
                except Exception:
                    continue
        return None


class WorkItemHistorySourceResolver:
    @staticmethod
    def resolve(
        zenhub_issue: dict[str, Any] | None,
        github_issue: dict[str, Any] | None,
        excel_data: dict[str, Any] | None,
    ) -> str:
        if github_issue:
            return "github"
        return "github"
