"""Client REST GitHub du template `mcp-github` (bibliothèque standard).

Consomme l'API REST GitHub (`/repos/{owner}/{repo}/...`) avec un jeton
d'accès passé par l'environnement (`GITHUB_TOKEN`) : le jeton n'est
jamais écrit dans le code ni dans les journaux.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any


class GitHubError(RuntimeError):
    """Erreur propre remontée au client MCP quand GitHub échoue."""


class GitHubClient:
    def __init__(
        self,
        repo: str | None = None,
        api_url: str | None = None,
        token: str | None = None,
    ) -> None:
        self._repo = repo or os.getenv("GITHUB_REPO", "")
        if "/" not in self._repo:
            raise GitHubError("GITHUB_REPO doit valoir « proprietaire/depot ».")
        self._base = (api_url or os.getenv("GITHUB_API_URL", "https://api.github.com")).rstrip("/")
        self._token = token if token is not None else os.getenv("GITHUB_TOKEN", "")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{self._base}{path}", data=data, method=method)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("Content-Type", "application/json")
        if self._token:
            req.add_header("Authorization", f"Bearer {self._token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310 - URL opérateur
                body = response.read().decode("utf-8")
        except Exception as exc:  # urllib.error.HTTPError / URLError
            raise GitHubError(f"GitHub injoignable ou en erreur sur {method} {path} : {exc}") from exc
        return json.loads(body) if body else {}

    # -- lecture ---------------------------------------------------------
    def list_pull_requests(self, state: str = "open") -> Any:
        return self._request("GET", f"/repos/{self._repo}/pulls?state={state}&per_page=50")

    def get_pull_request(self, number: int) -> Any:
        return self._request("GET", f"/repos/{self._repo}/pulls/{int(number)}")

    def list_issues(self, state: str = "open") -> Any:
        return self._request("GET", f"/repos/{self._repo}/issues?state={state}&per_page=50")

    # -- actions sensibles (garde dans tools.py) ---------------------------
    def merge_pull_request(self, number: int) -> Any:
        return self._request("PUT", f"/repos/{self._repo}/pulls/{int(number)}/merge", {"merge_method": "merge"})

    def close_issue(self, number: int) -> Any:
        return self._request("PATCH", f"/repos/{self._repo}/issues/{int(number)}", {"state": "closed"})
