from unittest.mock import patch

from django.test import TestCase

from apps.sync.models import SyncRun
from apps.sync.services.orchestrator import SyncOrchestrator


class SyncOrchestrationTests(TestCase):
    @patch("apps.sync.services.orchestrator.SyncOrchestrator._sync_github")
    def test_orchestrator_marks_success(self, mock_github):
        mock_github.return_value = {"issues": [], "pull_requests": [], "commits": [], "reviews_count": 0, "reviews_by_pr": {}}

        run = SyncOrchestrator().run()

        self.assertTrue(SyncRun.objects.filter(id=run.id).exists())
        self.assertIn(run.status, {SyncRun.STATUS_SUCCESS, SyncRun.STATUS_PARTIAL})
        self.assertTrue(run.github_ok)
