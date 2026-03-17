from __future__ import annotations

import logging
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

    def list_commits(self, since: str | None = None, until: str | None = None) -> list[dict[str, Any]]:
        path = f"/repos/{self.owner}/{self.repo}/commits"
        params = {"since": since, "until": until}
        return self._paginate(path, params=params)
