from __future__ import annotations

from typing import Any

from apps.workitems.models import WorkItem


def derive_canonical_key(
    github_issue_number: int | None = None,
    zenhub_issue_id: str | None = None,
    excel_task_id: str | None = None,
) -> str:
    if github_issue_number is not None:
        return f"gh:{github_issue_number}"
    if zenhub_issue_id:
        return f"zh:{zenhub_issue_id}"
    if excel_task_id:
        return f"xl:{excel_task_id}"
    raise ValueError("Cannot derive canonical key without any source identifier.")


def derive_excel_identifier(excel_data: dict[str, Any] | None) -> str | None:
    # Legacy helper retained for compatibility with historical tests/data.
    if not excel_data:
        return None
    raw_task_id = str(excel_data.get("task_id") or "").strip()
    return raw_task_id or None


def find_work_item(
    github_issue_number: int | None = None,
    zenhub_issue_id: str | None = None,
    excel_task_id: str | None = None,
) -> WorkItem | None:
    if github_issue_number is not None:
        return WorkItem.objects.filter(github_issue_number=github_issue_number).first()
    if zenhub_issue_id:
        return WorkItem.objects.filter(zenhub_issue_id=str(zenhub_issue_id)).first()
    if excel_task_id:
        return WorkItem.objects.filter(canonical_key=f"xl:{excel_task_id}").first()
    return None


def cautious_excel_issue_match(task_id: str, issue_lookup: dict[int, WorkItem]) -> WorkItem | None:
    # Disabled in GitHub-only mode.
    return None


def normalize_title(title: str | None) -> str:
    return (title or "").strip().lower()
