"""Tests the GitHub App client against a fake HTTP layer: token exchange, caching, headers and the 401 retry.
No network is used; time is a fake clock and the signing key is a throwaway.
"""

import json
from datetime import datetime, timezone

import httpx
import jwt
import pytest

from services.github.client import API_VERSION, GitHubApp, GitHubError

START = 1_800_000_000.0


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


class FakeGitHub:
    def __init__(self, clock):
        self.clock = clock
        self.requests = []
        self.token_posts = 0
        self.token_status = 201
        self.api_statuses = []
        self.write_statuses = []
        self.writes = []

    def handle(self, request):
        self.requests.append(request)
        path = request.url.path
        if request.method == "POST" and path.endswith("/access_tokens"):
            if self.token_status != 201:
                return httpx.Response(self.token_status, json={"message": "nope"})
            self.token_posts += 1
            installation = path.split("/")[3]
            expires = datetime.fromtimestamp(self.clock() + 3600, timezone.utc)
            return httpx.Response(201, json={
                "token": f"tok-{installation}-{self.token_posts}",
                "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
        if path == "/app":
            return httpx.Response(200, json={"name": "issuepilot-test"})
        if path.endswith("/installation"):
            return httpx.Response(200, json={"id": 99})
        if path == "/installation/repositories":
            status = self.api_statuses.pop(0) if self.api_statuses else 200
            if status != 200:
                return httpx.Response(status, json={"message": "bad credentials"})
            return httpx.Response(200, json={"repositories": [{"full_name": "owner/sandbox"}]})
        if request.method == "POST" and path.endswith(("/comments", "/labels")):
            status = self.write_statuses.pop(0) if self.write_statuses else None
            if status:
                return httpx.Response(status, json={"message": "rejected"})
            self.writes.append(json.loads(request.content))
            if path.endswith("/comments"):
                return httpx.Response(201, json={"id": 123, "html_url": "https://github.com/owner/sandbox/issues/5#issuecomment-123"})
            return httpx.Response(200, json=[{"name": "bug"}, {"name": "question"}])
        return httpx.Response(404)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def fake(clock):
    return FakeGitHub(clock)


@pytest.fixture
def app(fake, clock, app_key_pair):
    http = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(fake.handle))
    return GitHubApp("client-abc", app_key_pair[0], http=http, clock=clock)


def bearer(request):
    return request.headers["Authorization"].removeprefix("Bearer ")


def test_token_request_carries_the_app_jwt_and_api_headers(app, fake, app_key_pair):
    app.installation_token(7)
    request = fake.requests[0]
    claims = jwt.decode(bearer(request), app_key_pair[1], algorithms=["RS256"],
                        options={"verify_exp": False, "verify_iat": False})
    assert (request.method, request.url.path) == ("POST", "/app/installations/7/access_tokens")
    assert claims["iss"] == "client-abc"
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == API_VERSION


def test_token_is_reused_while_fresh(app, fake):
    first = app.installation_token(7)
    assert app.installation_token(7) == first
    assert (fake.token_posts, app.token_requests) == (1, 1)


def test_token_is_still_cached_just_outside_the_refresh_margin(app, fake, clock):
    app.installation_token(7)
    clock.now += 3600 - 301
    app.installation_token(7)
    assert fake.token_posts == 1


def test_token_is_replaced_inside_the_refresh_margin(app, fake, clock):
    first = app.installation_token(7)
    clock.now += 3600 - 299
    assert app.installation_token(7) != first
    assert fake.token_posts == 2


def test_each_installation_gets_its_own_token(app, fake):
    assert app.installation_token(7) != app.installation_token(8)
    assert fake.token_posts == 2


def test_api_calls_send_the_installation_token(app, fake):
    assert app.installation_repositories(7) == ["owner/sandbox"]
    assert bearer(fake.requests[-1]) == "tok-7-1"


def test_one_401_clears_the_token_and_retries(app, fake):
    fake.api_statuses = [401]
    assert app.installation_repositories(7) == ["owner/sandbox"]
    assert fake.token_posts == 2
    assert bearer(fake.requests[-1]) == "tok-7-2"


def test_two_401s_in_a_row_raise(app, fake):
    fake.api_statuses = [401, 401]
    with pytest.raises(GitHubError) as error:
        app.installation_repositories(7)
    assert error.value.status_code == 401


def test_failed_token_exchange_raises_without_credentials_in_the_message(app, fake):
    fake.token_status = 404
    with pytest.raises(GitHubError) as error:
        app.installation_token(7)
    assert error.value.status_code == 404
    assert "Bearer" not in str(error.value)


def test_get_app_returns_the_app_record(app):
    assert app.get_app() == {"name": "issuepilot-test"}


def test_find_installation_id_reads_the_repo_installation(app, fake):
    assert app.find_installation_id("owner", "sandbox") == 99
    assert fake.requests[0].url.path == "/repos/owner/sandbox/installation"


def test_post_comment_sends_the_body_and_returns_the_id_and_url(app, fake):
    result = app.post_comment(7, "owner/sandbox", 5, "Possible duplicate of #3.")
    request = fake.requests[-1]
    assert (request.method, request.url.path) == ("POST", "/repos/owner/sandbox/issues/5/comments")
    assert bearer(request) == "tok-7-1"
    assert fake.writes == [{"body": "Possible duplicate of #3."}]
    assert result == {"id": 123, "html_url": "https://github.com/owner/sandbox/issues/5#issuecomment-123"}


def test_add_labels_sends_the_names_and_returns_the_issue_labels(app, fake):
    assert app.add_labels(7, "owner/sandbox", 5, ["bug"]) == ["bug", "question"]
    assert fake.requests[-1].url.path == "/repos/owner/sandbox/issues/5/labels"
    assert fake.writes == [{"labels": ["bug"]}]


@pytest.mark.parametrize("status", [404, 422])
def test_a_rejected_write_raises_with_the_status(app, fake, status):
    fake.write_statuses = [status]
    with pytest.raises(GitHubError) as comment_error:
        app.post_comment(7, "owner/sandbox", 5, "hi")
    fake.write_statuses = [status]
    with pytest.raises(GitHubError) as label_error:
        app.add_labels(7, "owner/sandbox", 5, ["bug"])
    assert comment_error.value.status_code == label_error.value.status_code == status
    assert fake.writes == []


def test_a_write_retries_once_after_a_401(app, fake):
    fake.write_statuses = [401]
    app.post_comment(7, "owner/sandbox", 5, "hi")
    assert fake.token_posts == 2
    assert fake.writes == [{"body": "hi"}]
