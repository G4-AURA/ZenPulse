from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.workitems.models import Developer, WorkItem


class DashboardViewTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="admin", password="admin123")
        self.client.force_login(user)
        self.dev_a = Developer.objects.create(github_username="alice")
        self.dev_b = Developer.objects.create(github_username="bob")
        now = timezone.now()
        WorkItem.objects.create(
            canonical_key="gh:101",
            github_issue_number=101,
            external_title="Task A",
            normalized_title="task a",
            current_status=WorkItem.STATUS_CLOSED,
            assignee=self.dev_a,
            date_created=now - timedelta(days=2),
            date_closed=now - timedelta(days=1),
        )
        WorkItem.objects.create(
            canonical_key="gh:102",
            github_issue_number=102,
            external_title="Task B",
            normalized_title="task b",
            current_status=WorkItem.STATUS_CLOSED,
            assignee=self.dev_b,
            date_created=now - timedelta(days=2),
            date_closed=now - timedelta(days=1),
        )

    def test_overview_loads(self):
        response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.status_code, 200)

    def test_overview_developer_filter_scopes_kpis(self):
        response = self.client.get(reverse("dashboard:overview"), {"developer": self.dev_a.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["kpi_closed_tasks"], 1)

    def test_sync_center_loads(self):
        response = self.client.get(reverse("sync:center"))
        self.assertEqual(response.status_code, 200)

    def test_sync_history_partial_loads(self):
        response = self.client.get(reverse("sync:history"))
        self.assertEqual(response.status_code, 200)

    def test_explorer_loads(self):
        response = self.client.get(reverse("workitems:explorer"))
        self.assertEqual(response.status_code, 200)
