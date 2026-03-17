from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from apps.integrations.clients.zenhub import ZenHubClient


class ZenHubClientTests(SimpleTestCase):
    @patch("apps.integrations.clients.zenhub.requests.Session.post")
    def test_execute_returns_data(self, mock_post):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"data": {"workspace": {"id": "1"}}}
        mock_post.return_value = response

        client = ZenHubClient(api_token="token")
        payload = client.execute("Any", "query { workspace { id } }")

        self.assertIn("data", payload)
