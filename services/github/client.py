"""Calls the GitHub REST API as the App: a JWT for app endpoints, cached installation tokens for the rest.
A token is reused until 5 minutes before it expires; a 401 clears it and the call is retried once.
"""

import time
from datetime import datetime

import httpx

from services.common.config import github_app_client_id, github_app_private_key_path
from services.github.auth import make_app_jwt, read_private_key

API_URL = "https://api.github.com"
API_VERSION = "2026-03-10"
TOKEN_REFRESH_MARGIN_SECONDS = 300


class GitHubError(RuntimeError):
    def __init__(self, status_code: int, method: str, path: str):
        super().__init__(f"GitHub returned {status_code} for {method} {path}")
        self.status_code = status_code


class GitHubApp:
    def __init__(self, client_id, private_key, http=None, clock=time.time):
        self._client_id = client_id
        self._private_key = private_key
        self._http = http or httpx.Client(base_url=API_URL, timeout=10.0)
        self._clock = clock
        self._tokens: dict[int, tuple[str, float]] = {}
        self.token_requests = 0

    @classmethod
    def from_env(cls) -> "GitHubApp":
        return cls(github_app_client_id(), read_private_key(github_app_private_key_path()))

    def get_app(self) -> dict:
        return self._as_app("GET", "/app").json()

    def find_installation_id(self, owner: str, repo: str) -> int:
        return self._as_app("GET", f"/repos/{owner}/{repo}/installation").json()["id"]

    def installation_token(self, installation_id: int) -> str:
        cached = self._tokens.get(installation_id)
        if cached and self._clock() < cached[1] - TOKEN_REFRESH_MARGIN_SECONDS:
            return cached[0]
        self.token_requests += 1
        body = self._as_app("POST", f"/app/installations/{installation_id}/access_tokens").json()
        expires = datetime.fromisoformat(body["expires_at"]).timestamp()
        self._tokens[installation_id] = (body["token"], expires)
        return body["token"]

    def installation_repositories(self, installation_id: int) -> list[str]:
        response = self._as_installation("GET", "/installation/repositories", installation_id)
        return [repo["full_name"] for repo in response.json()["repositories"]]  # first page only, enough for one sandbox repo

    def post_comment(self, installation_id: int, full_name: str, issue_number: int, body: str) -> dict:
        path = f"/repos/{full_name}/issues/{issue_number}/comments"
        data = self._as_installation("POST", path, installation_id, json={"body": body}).json()
        return {"id": data["id"], "html_url": data["html_url"]}

    def add_labels(self, installation_id: int, full_name: str, issue_number: int, labels: list[str]) -> list[str]:
        path = f"/repos/{full_name}/issues/{issue_number}/labels"
        data = self._as_installation("POST", path, installation_id, json={"labels": labels}).json()  # appends; the issue's other labels stay
        return [label["name"] for label in data]

    def _headers(self, bearer: str) -> dict[str, str]:
        return {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "Authorization": f"Bearer {bearer}",
        }

    def _send(self, method: str, path: str, bearer: str, json: dict | None = None) -> httpx.Response:
        return self._http.request(method, path, headers=self._headers(bearer), json=json)

    def _check(self, response: httpx.Response, method: str, path: str) -> httpx.Response:
        if response.is_error:
            raise GitHubError(response.status_code, method, path)
        return response

    def _as_app(self, method: str, path: str) -> httpx.Response:
        token = make_app_jwt(self._client_id, self._private_key, now=self._clock())
        return self._check(self._send(method, path, token), method, path)

    def _as_installation(self, method: str, path: str, installation_id: int, json: dict | None = None) -> httpx.Response:
        for _ in range(2):  # the second pass is the single retry with a fresh token
            response = self._send(method, path, self.installation_token(installation_id), json)
            if response.status_code != 401:
                break
            self._tokens.pop(installation_id, None)
        return self._check(response, method, path)
