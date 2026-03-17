from unittest.mock import patch

from django.test import TestCase

from apps.sync.models import SyncRun
from apps.sync.services.orchestrator import SyncOrchestrator


class SyncOrchestrationTests(TestCase):
    @patch("apps.sync.services.orchestrator.SyncOrchestrator._sync_zenhub")
    @patch("apps.sync.services.orchestrator.SyncOrchestrator._sync_github")
    @patch("apps.sync.services.orchestrator.SyncOrchestrator._sync_excel")
    def test_orchestrator_marks_success(self, mock_excel, mock_github, mock_zenhub):
        mock_zenhub.return_value = {"payloads": [], "issues": []}
        mock_github.return_value = {"issues": [], "pull_requests": [], "commits": [], "reviews_count": 0, "reviews_by_pr": {}}
        mock_excel.return_value = ([], [])

        run = SyncOrchestrator().run()

        self.assertTrue(SyncRun.objects.filter(id=run.id).exists())
        self.assertIn(run.status, {SyncRun.STATUS_SUCCESS, SyncRun.STATUS_PARTIAL})
