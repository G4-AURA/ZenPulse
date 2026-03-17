from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.analytics.models import DailyProjectSnapshot
from apps.analytics.services.metrics import MetricsService
from apps.analytics.services.snapshots import SnapshotService
from apps.workitems.models import WorkItem


class MetricsSnapshotTests(TestCase):
    def setUp(self):
        now = timezone.now()
        WorkItem.objects.create(
            canonical_key="gh:1",
            github_issue_number=1,
            external_title="Item 1",
            normalized_title="item 1",
            current_status=WorkItem.STATUS_CLOSED,
            date_created=now - timedelta(days=2),
            date_closed=now - timedelta(days=1),
        )

    def test_throughput_metric(self):
        service = MetricsService()
        today = timezone.localdate()
        result = service.throughput_trend(today - timedelta(days=3), today)
        self.assertTrue(isinstance(result.value, list))

    def test_snapshot_generation(self):
        snapshot, _ = SnapshotService().create_or_update_today_snapshots()
        self.assertTrue(DailyProjectSnapshot.objects.filter(id=snapshot.id).exists())
