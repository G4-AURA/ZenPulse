from __future__ import annotations

import logging
import re
import time
from typing import Any

import requests
from django.conf import settings

from .exceptions import IntegrationAuthError, IntegrationRequestError

logger = logging.getLogger(__name__)


class GitHubClient:
    """Thin GitHub REST client with pagination and defensive retries."""

    base_url = "https://api.github.com"

    def __init__(self, token: str | None = None, owner: str | None = None, repo: str | None = None) -> None:
        self.token = token or settings.GITHUB_TOKEN
        self.owner = owner or settings.GITHUB_OWNER
        self.repo = repo or settings.GITHUB_REPO
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Authorization": f"Bearer {self.token}",
                "User-Agent": "zenpulse-local-analytics",
            }
        )

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None) -> requests.Response:
        if not self.token:
            raise IntegrationAuthError("GITHUB_TOKEN is not configured.")

        url = f"{self.base_url}{path}"
        retries = 3
        for attempt in range(1, retries + 1):
            response = self.session.request(method, url, params=params, timeout=30)
            if response.status_code in {401, 403}:
                raise IntegrationAuthError(f"GitHub authentication/authorization failed ({response.status_code}).")
            if response.status_code >= 500 and attempt < retries:
                time.sleep(attempt)
                continue
            if response.status_code >= 400:
                raise IntegrationRequestError(f"GitHub request failed: {response.status_code} {response.text}")
            return response
        raise IntegrationRequestError("GitHub request failed after retries.")

    def _paginate(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        data: list[dict[str, Any]] = []

        while True:
            params["page"] = page
            response = self._request("GET", path, params=params)
            page_items = response.json()
            if not isinstance(page_items, list):
                break
            data.extend(page_items)
            if len(page_items) < params["per_page"]:
                break
            page += 1

        return data

    def get_repository_metadata(self) -> dict[str, Any]:
        path = f"/repos/{self.owner}/{self.repo}"
        return self._request("GET", path).json()

    def list_issues(self, state: str = "all", since: str | None = None) -> list[dict[str, Any]]:
        path = f"/repos/{self.owner}/{self.repo}/issues"
        params: dict[str, Any] = {"state": state, "since": since}
        return self._paginate(path, params=params)

    def list_pull_requests(self, state: str = "all") -> list[dict[str, Any]]:
        path = f"/repos/{self.owner}/{self.repo}/pulls"
        return self._paginate(path, params={"state": state})

    def list_pull_request_reviews(self, pr_number: int) -> list[dict[str, Any]]:
        path = f"/repos/{self.owner}/{self.repo}/pulls/{pr_number}/reviews"
        return self._paginate(path)

    def list_commits(self, since: str | None = None, until: str | None = None, sha: str | None = None) -> list[dict[str, Any]]:
        path = f"/repos/{self.owner}/{self.repo}/commits"
        params = {"since": since, "until": until, "sha": sha}
        return self._paginate(path, params=params)

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        if not self.token:
            raise IntegrationAuthError("GITHUB_TOKEN is not configured.")

        url = f"{self.base_url}/graphql"
        retries = 3
        payload = {"query": query, "variables": variables}
        for attempt in range(1, retries + 1):
            response = self.session.request("POST", url, json=payload, timeout=30)
            if response.status_code in {401, 403}:
                raise IntegrationAuthError(f"GitHub authentication/authorization failed ({response.status_code}).")
            if response.status_code >= 500 and attempt < retries:
                time.sleep(attempt)
                continue
            if response.status_code >= 400:
                raise IntegrationRequestError(f"GitHub GraphQL request failed: {response.status_code} {response.text}")

            data = response.json()
            if data.get("errors"):
                raise IntegrationRequestError(f"GitHub GraphQL returned errors: {data['errors']}")
            return data
        raise IntegrationRequestError("GitHub GraphQL request failed after retries.")

    def fetch_issue_project_estimates(self) -> dict[int, float]:
        """
        Best-effort estimate extraction from GitHub Projects field values.

        Returns a map issue_number -> estimate_points.
        """
        query = """
        query RepoIssueProjectEstimates($owner: String!, $repo: String!, $cursor: String) {
          repository(owner: $owner, name: $repo) {
            issues(first: 100, after: $cursor, states: [OPEN, CLOSED]) {
              nodes {
                number
                projectItems(first: 20) {
                  nodes {
                    fieldValues(first: 30) {
                      nodes {
                        ... on ProjectV2ItemFieldNumberValue {
                          number
                          field {
                            ... on ProjectV2Field { name }
                            ... on ProjectV2SingleSelectField { name }
                            ... on ProjectV2IterationField { name }
                          }
                        }
                        ... on ProjectV2ItemFieldTextValue {
                          text
                          field {
                            ... on ProjectV2Field { name }
                            ... on ProjectV2SingleSelectField { name }
                            ... on ProjectV2IterationField { name }
                          }
                        }
                        ... on ProjectV2ItemFieldSingleSelectValue {
                          name
                          field {
                            ... on ProjectV2Field { name }
                            ... on ProjectV2SingleSelectField { name }
                            ... on ProjectV2IterationField { name }
                          }
                        }
                      }
                    }
                  }
                }
              }
              pageInfo {
                hasNextPage
                endCursor
              }
            }
          }
        }
        """

        cursor: str | None = None
        estimates: dict[int, float] = {}
        while True:
            payload = self._graphql(
                query=query,
                variables={
                    "owner": self.owner,
                    "repo": self.repo,
                    "cursor": cursor,
                },
            )
            issues_data = (((payload.get("data") or {}).get("repository") or {}).get("issues") or {})
            nodes = issues_data.get("nodes") or []
            for issue in nodes:
                number = issue.get("number")
                if not number:
                    continue
                field_nodes: list[dict[str, Any]] = []
                for project_item in (issue.get("projectItems") or {}).get("nodes") or []:
                    field_nodes.extend(((project_item.get("fieldValues") or {}).get("nodes") or []))
                estimate = self._extract_estimate_from_project_field_nodes(field_nodes)
                if estimate is not None:
                    estimates[int(number)] = estimate

            page_info = issues_data.get("pageInfo") or {}
            if not page_info.get("hasNextPage"):
                break
            cursor = page_info.get("endCursor")

        return estimates

    @staticmethod
    def _extract_estimate_from_project_field_nodes(field_nodes: list[dict[str, Any]]) -> float | None:
        estimate_keywords = ("estimate", "story point", "points", "sp")
        fallback_numeric: float | None = None
        for node in field_nodes:
            field_name = str(((node.get("field") or {}).get("name")) or "").strip().lower()
            numeric_value = node.get("number")
            if numeric_value is None:
                text_candidate = str(node.get("text") or node.get("name") or "").strip()
                match = re.search(r"\d+(?:\.\d+)?", text_candidate)
                numeric_value = float(match.group(0)) if match else None

            if numeric_value is None:
                continue
            if any(keyword in field_name for keyword in estimate_keywords):
                return float(numeric_value)
            if fallback_numeric is None:
                fallback_numeric = float(numeric_value)
        return fallback_numeric
