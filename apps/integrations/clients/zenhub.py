from __future__ import annotations

import logging
import time
from typing import Any

import requests
from django.conf import settings

from .exceptions import IntegrationAuthError, IntegrationRequestError

logger = logging.getLogger(__name__)


class ZenHubClient:
    """ZenHub GraphQL client for workspace/board issue metadata."""

    endpoint = "https://api.zenhub.com/public/graphql"

    def __init__(self, api_token: str | None = None) -> None:
        self.api_token = api_token or settings.ZENHUB_API_TOKEN
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Content-Type": "application/json",
                "User-Agent": "zenpulse-local-analytics",
            }
        )

    def _auth_header_variants(self) -> list[dict[str, str]]:
        token = self.api_token or ""
        return [
            {"Authorization": f"Bearer {token}"},
            {"X-Authentication-Token": token},
            {"x-api-key": token},
            {"Authorization": token},
        ]

    def execute(
        self,
        query_name: str,
        query: str,
        variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.api_token:
            raise IntegrationAuthError("ZENHUB_API_TOKEN is not configured.")

        payload = {"query": query, "variables": variables or {}}
        retries = 3
        for auth_headers in self._auth_header_variants():
            for attempt in range(1, retries + 1):
                headers = dict(self.session.headers)
                headers.update(auth_headers)
                response = self.session.post(self.endpoint, headers=headers, json=payload, timeout=30)
                if response.status_code in {401, 403}:
                    # Try next auth header variant.
                    break
                if response.status_code >= 500 and attempt < retries:
                    time.sleep(attempt)
                    continue
                if response.status_code >= 400:
                    raise IntegrationRequestError(f"ZenHub request failed: {response.status_code} {response.text}")
                response_json = response.json()
                if response_json.get("errors"):
                    raise IntegrationRequestError(f"ZenHub GraphQL errors in {query_name}: {response_json['errors']}")
                return response_json
        raise IntegrationRequestError("ZenHub request failed after retries.")

    def fetch_workspace_snapshot(self, workspace_id: str, board_id: str | None = None) -> dict[str, Any]:
        """
        Minimal board snapshot query.

        This is intentionally narrow and defensive because ZenHub GraphQL shapes may vary
        by account plan/version. Extend query fields incrementally.
        """
        query = """
        query WorkspaceSnapshot($workspaceId: ID!) {
          workspace(id: $workspaceId) {
            id
            name
            pipelinesConnection(first: 50) {
              nodes {
                id
                name
              }
            }
          }
        }
        """
        variables = {"workspaceId": workspace_id}
        return self.execute("WorkspaceSnapshot", query, variables)
