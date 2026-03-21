from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from apps.integrations.clients.github import GitHubClient


class GitHubClientTests(SimpleTestCase):
    @patch("apps.integrations.clients.github.requests.Session.request")
    def test_repository_metadata(self, mock_request):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"id": 1, "name": "Entrega-S1"}
        mock_request.return_value = response

        client = GitHubClient(token="token", owner="G4-AURA", repo="Entrega-S1")
        metadata = client.get_repository_metadata()

        self.assertEqual(metadata["name"], "Entrega-S1")

    def test_extract_estimate_from_project_field_nodes(self):
        nodes = [
            {
                "number": 5,
                "field": {"name": "Estimate"},
            }
        ]
        value = GitHubClient._extract_estimate_from_project_field_nodes(nodes)
        self.assertEqual(value, 5.0)
