from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.workitems.models import Sprint


class PdfReportTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="admin", password="admin123")
        self.client.force_login(user)
        today = timezone.localdate()
        self.sprint = Sprint.objects.create(
            name="Sprint A",
            start_date=today - timedelta(days=7),
            end_date=today,
            is_active=True,
        )

    def test_pdf_endpoint_smoke(self):
        response = self.client.get(reverse("reports:sprint_pdf", kwargs={"sprint_id": self.sprint.id}))
        self.assertEqual(response.status_code, 200)
