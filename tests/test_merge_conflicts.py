from django.test import TestCase

from apps.workitems.models import SourceConflict, WorkItem
from apps.workitems.services.merge import WorkItemMergeService


class MergeConflictTests(TestCase):
    def test_github_merge_derives_blocked_and_estimate(self):
        service = WorkItemMergeService()
        item = service.merge_work_item(
            github_issue={
                "number": 10,
                "title": "Initial",
                "state": "open",
                "labels": [{"name": "blocked"}, {"name": "estimate: 5"}],
            }
        )

        self.assertTrue(WorkItem.objects.filter(id=item.id).exists())
        self.assertEqual(item.canonical_key, "gh:10")
        self.assertTrue(item.is_blocked)
        self.assertEqual(float(item.estimate_points), 5.0)

    def test_conflict_detection_is_disabled_in_github_only_mode(self):
        service = WorkItemMergeService()
        item = service.merge_work_item(github_issue={"number": 20, "title": "Task", "state": "open"})

        service.detect_conflicts(
            item,
            zenhub_issue={"state": "closed"},
            github_issue={"state": "open", "title": "Task"},
            excel_data={"task_name": "Task"},
        )

        self.assertEqual(SourceConflict.objects.count(), 0)
