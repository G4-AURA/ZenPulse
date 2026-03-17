from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class DashboardViewTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="admin", password="admin123")
        self.client.force_login(user)

    def test_overview_loads(self):
        response = self.client.get(reverse("dashboard:overview"))
        self.assertEqual(response.status_code, 200)

    def test_sync_center_loads(self):
        response = self.client.get(reverse("sync:center"))
        self.assertEqual(response.status_code, 200)

    def test_explorer_loads(self):
        response = self.client.get(reverse("workitems:explorer"))
        self.assertEqual(response.status_code, 200)
