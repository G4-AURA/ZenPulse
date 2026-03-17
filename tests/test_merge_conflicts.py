from django.test import TestCase

from apps.workitems.models import SourceConflict, WorkItem
from apps.workitems.services.merge import WorkItemMergeService


class MergeConflictTests(TestCase):
    def test_merge_and_conflict_detection(self):
        service = WorkItemMergeService()
        item = service.merge_work_item(github_issue={"number": 10, "title": "Initial", "state": "open"})

        service.detect_conflicts(
            item,
            zenhub_issue={"state": "closed"},
            github_issue={"state": "open", "title": "Title GH"},
            excel_data={"task_name": "Different title"},
        )

        self.assertTrue(WorkItem.objects.filter(id=item.id).exists())
        self.assertGreaterEqual(SourceConflict.objects.count(), 1)

    def test_excel_row_without_task_id_creates_deterministic_auto_key(self):
        service = WorkItemMergeService()
        row = {
            "task_id": "",
            "task_name": "Implement analytics card",
            "responsible": "alice",
            "date_assigned": None,
            "deadline": None,
            "start_date": None,
            "end_date": None,
            "estimated_time_h": 4,
            "actual_time_h": None,
            "delay_days": 0,
            "delayed_flag": False,
            "notes": "",
        }

        item1 = service.merge_work_item(excel_data=row)
        item2 = service.merge_work_item(excel_data=row)

        self.assertTrue(item1.canonical_key.startswith("xl:auto-"))
        self.assertEqual(item1.id, item2.id)
