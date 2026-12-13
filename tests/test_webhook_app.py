"""Tests for the webhook receiver against the migrated test database: status codes, stored rows and duplicates."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.common.db.models import Repo, WebhookEvent
from services.webhook.app import create_app
from services.webhook.signature import sign

SECRET = "test-secret"
URL = "/webhooks/github"


@pytest.fixture
def connection(migrated_engine):
    conn = migrated_engine.connect()
    outer = conn.begin()
    yield conn
    outer.rollback()
    conn.close()


@pytest.fixture
def session(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        yield s


@pytest.fixture
def client(connection):
    def factory():
        return Session(bind=connection, join_transaction_mode="create_savepoint")

    return TestClient(create_app(secret=SECRET, session_factory=factory))


def body_of(payload):
    return json.dumps(payload).encode()


def post(client, payload=None, *, event="issues", delivery="d-1", signature="auto", raw=None):
    body = raw if raw is not None else body_of(payload if payload is not None else {"action": "opened"})
    headers = {"content-type": "application/json"}
    if event is not None:
        headers["x-github-event"] = event
    if delivery is not None:
        headers["x-github-delivery"] = delivery
    if signature == "auto":
        headers["x-hub-signature-256"] = sign(body, SECRET)
    elif signature is not None:
        headers["x-hub-signature-256"] = signature
    return client.post(URL, content=body, headers=headers)


def rows(session):
    return session.scalars(select(WebhookEvent)).all()


def test_a_new_signed_delivery_is_stored(client, session):
    response = post(client)
    assert response.status_code == 202
    saved = rows(session)
    assert len(saved) == 1
    assert saved[0].delivery_id == "d-1"
    assert saved[0].event_type == "issues"
    assert saved[0].status == "received"
    assert saved[0].payload == {"action": "opened"}


def test_the_same_delivery_twice_leaves_one_row(client, session):
    assert post(client).status_code == 202
    assert post(client).status_code == 200
    assert len(rows(session)) == 1


def test_a_wrong_signature_is_rejected_and_nothing_is_saved(client, session):
    assert post(client, signature="sha256=" + "0" * 64).status_code == 401
    assert rows(session) == []


def test_a_missing_signature_is_rejected(client, session):
    assert post(client, signature=None).status_code == 401
    assert rows(session) == []


def test_a_tampered_body_is_rejected(client, session):
    original = body_of({"action": "opened"})
    headers = {
        "x-github-event": "issues",
        "x-github-delivery": "d-1",
        "x-hub-signature-256": sign(original, SECRET),
    }
    response = client.post(URL, content=original + b" ", headers=headers)
    assert response.status_code == 401
    assert rows(session) == []


def test_a_missing_delivery_header_is_a_bad_request(client, session):
    assert post(client, delivery=None).status_code == 400
    assert rows(session) == []


def test_a_missing_event_header_is_a_bad_request(client, session):
    assert post(client, event=None).status_code == 400
    assert rows(session) == []


def test_signed_but_malformed_json_is_a_bad_request(client, session):
    assert post(client, raw=b"{not json").status_code == 400
    assert rows(session) == []


def test_signed_json_that_is_not_an_object_is_a_bad_request(client, session):
    assert post(client, raw=b"[1, 2]").status_code == 400
    assert rows(session) == []


def test_a_ping_is_acknowledged_and_not_stored(client, session):
    response = post(client, {"zen": "Keep it logically awesome."}, event="ping")
    assert response.status_code == 200
    assert rows(session) == []


def test_an_unknown_repository_is_stored_without_a_repo_link(client, session):
    post(client, {"action": "opened", "repository": {"id": 999}})
    assert rows(session)[0].repo_id is None


def test_a_known_repository_is_linked(client, session):
    repo = Repo(github_id=555, full_name="owner/project")
    session.add(repo)
    session.flush()
    post(client, {"action": "opened", "repository": {"id": 555}})
    assert rows(session)[0].repo_id == repo.id


def test_an_event_other_than_issues_is_still_stored(client, session):
    assert post(client, {"ref": "refs/heads/main"}, event="push").status_code == 202
    assert rows(session)[0].event_type == "push"


def test_a_nul_escape_in_the_payload_does_not_break_storage(client, session):
    assert post(client, raw=b'{"title": "a\\u0000b"}').status_code == 202
    assert rows(session)[0].payload == {"title": "ab"}


def test_an_empty_secret_is_refused_at_startup():
    with pytest.raises(ValueError):
        create_app(secret="", session_factory=lambda: None)
