from __future__ import annotations

from django.utils import timezone

from apps.workitems.models import WorkItem, WorkItemHistory


def record_work_item_history_if_changed(work_item: WorkItem, source: str) -> None:
    last = work_item.history_entries.order_by("-captured_at").first()
    fields = {
        "status": work_item.current_status,
        "pipeline_name": work_item.pipeline_name,
        "assignee_id": work_item.assignee_id,
        "estimate_points": work_item.estimate_points,
        "is_blocked": work_item.is_blocked,
    }

    if last:
        unchanged = (
            last.status == fields["status"]
            and last.pipeline_name == fields["pipeline_name"]
            and last.assignee_id == fields["assignee_id"]
            and last.estimate_points == fields["estimate_points"]
            and last.is_blocked == fields["is_blocked"]
        )
        if unchanged:
            return

    WorkItemHistory.objects.create(
        work_item=work_item,
        source=source,
        status=fields["status"] or WorkItem.STATUS_UNKNOWN,
        pipeline_name=fields["pipeline_name"],
        assignee_id=fields["assignee_id"],
        estimate_points=fields["estimate_points"],
        is_blocked=fields["is_blocked"],
        captured_at=timezone.now(),
        snapshot_date=timezone.localdate(),
    )
