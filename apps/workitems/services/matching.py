from __future__ import annotations

import hashlib
from typing import Any

from apps.workitems.models import WorkItem


def derive_canonical_key(
    github_issue_number: int | None = None,
    zenhub_issue_id: str | None = None,
    excel_task_id: str | None = None,
) -> str:
    if zenhub_issue_id:
        return f"zh:{zenhub_issue_id}"
    if github_issue_number is not None:
        return f"gh:{github_issue_number}"
    if excel_task_id:
        return f"xl:{excel_task_id}"
    raise ValueError("Cannot derive canonical key without any source identifier.")


def derive_excel_identifier(excel_data: dict[str, Any] | None) -> str | None:
    """
    Resolve a stable Excel identifier.

    Priority:
    1) explicit Task ID
    2) deterministic hash fallback for rows lacking Task ID
    """
    if not excel_data:
        return None

    raw_task_id = str(excel_data.get("task_id") or "").strip()
    if raw_task_id:
        return raw_task_id

    seed_parts = [
        normalize_title(excel_data.get("task_name")),
        str(excel_data.get("responsible") or "").strip().lower(),
        str(excel_data.get("date_assigned") or ""),
        str(excel_data.get("deadline") or ""),
        str(excel_data.get("start_date") or ""),
        str(excel_data.get("end_date") or ""),
        str(excel_data.get("estimated_time_h") or ""),
    ]
    seed = "|".join(seed_parts).strip("|")
    if not seed:
        return None

    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]
    return f"auto-{digest}"


def find_work_item(
    github_issue_number: int | None = None,
    zenhub_issue_id: str | None = None,
    excel_task_id: str | None = None,
) -> WorkItem | None:
    candidates = WorkItem.objects.none()
    if zenhub_issue_id:
        candidates = WorkItem.objects.filter(zenhub_issue_id=str(zenhub_issue_id))
    elif github_issue_number is not None:
        candidates = WorkItem.objects.filter(github_issue_number=github_issue_number)
    elif excel_task_id:
        candidates = WorkItem.objects.filter(canonical_key=f"xl:{excel_task_id}")
        if not candidates.exists():
            try:
                numeric_task_id = int(str(excel_task_id).strip())
                candidates = WorkItem.objects.filter(github_issue_number=numeric_task_id)
            except ValueError:
                pass

    return candidates.first()


def cautious_excel_issue_match(task_id: str, issue_lookup: dict[int, WorkItem]) -> WorkItem | None:
    """
    Match Excel row by Task ID only when safe.

    Accepted:
    - integer task id that maps exactly to one known GitHub issue number.
    """
    if not task_id:
        return None
    try:
        as_int = int(str(task_id).strip())
    except ValueError:
        return None
    return issue_lookup.get(as_int)


def normalize_title(title: str | None) -> str:
    return (title or "").strip().lower()
