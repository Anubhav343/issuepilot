"""Tests for TriageHandler against the migrated test database: dry-run recording, kill switch, hourly cap, live mode, repeats and rollback."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sqlalchemy import func, select

from services.common.db.models import BotAction, Issue, Prediction, Repo, WebhookEvent
from services.triage.handler import TriageHandler

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
TITLE = "Terminal crashes when I open a second split pane"
BODY = "Open the terminal, split it twice and the window closes without any error message at all"


def unit(*values):
    vector = np.zeros(384)
    for position, value in enumerate(values):
        vector[position] = value
    return (vector / np.linalg.norm(vector)).tolist()


class FakeEmbedder:
    label = "test-embedder"

    def __init__(self, vector):
        self.vector = vector

    def embed(self, title, body):
        return self.vector


class FakeLabeler:
    name = "issuepilot-labeler"
    version = "1"

    def predict(self, title, body):
        return {"bug": 0.7, "feature": 0.2, "question": 0.1}


class BrokenLabeler(FakeLabeler):
    def predict(self, title, body):
        raise RuntimeError("model failed")


@pytest.fixture
def repo(db_session):
    repo = Repo(github_id=555, full_name="a/one", label_threshold=0.5)
    db_session.add(repo)
    db_session.flush()
    return repo


@pytest.fixture
def older(db_session, repo):
    issue = Issue(
        repo_id=repo.id,
        number=1,
        title=TITLE,
        body=BODY,
        created_at=START,
        embedding=unit(1, 0),
        embedding_model="test",
    )
    db_session.add(issue)
    db_session.flush()
    return issue


def make_event(session, delivery="d-1", number=10):
    payload = {
        "action": "opened",
        "issue": {"number": number, "title": TITLE, "body": BODY, "created_at": "2026-02-01T00:00:00Z"},
        "repository": {"id": 555},
    }
    event = WebhookEvent(delivery_id=delivery, event_type="issues", payload=payload, status="queued")
    session.add(event)
    session.flush()
    return event


def actions(session):
    return session.scalars(select(BotAction).order_by(BotAction.id)).all()


def run(session, event, vector=None, labeler=None):
    TriageHandler(FakeEmbedder(vector or unit(1, 0)), labeler or FakeLabeler())(event)


def test_a_duplicate_comment_and_a_label_are_recorded_as_dry_run(db_session, repo, older):
    event = make_event(db_session)
    run(db_session, event)
    rows = {row.action_type: row for row in actions(db_session)}
    assert set(rows) == {"comment", "label"}
    assert all(row.dry_run and row.delivery_id == "d-1" for row in rows.values())
    assert rows["comment"].payload["duplicate_of"] == 1
    assert "#1" in rows["comment"].payload["body"]
    assert rows["label"].payload["label"] == "bug"


def test_nothing_is_recorded_when_nothing_is_planned(db_session, repo, older):
    repo.label_threshold = None
    event = make_event(db_session)
    run(db_session, event, vector=unit(0, 1))
    assert actions(db_session) == []
    assert db_session.scalar(select(func.count()).select_from(Prediction)) == 1


def test_kill_switch_stores_the_issue_but_records_no_actions(db_session, repo, older):
    repo.kill_switch = True
    event = make_event(db_session)
    run(db_session, event)
    assert actions(db_session) == []
    assert db_session.scalar(select(func.count()).select_from(Issue).where(Issue.number == 10)) == 1
    assert db_session.scalar(select(func.count()).select_from(Prediction)) == 1


def test_hourly_cap_skips_the_comment_but_not_the_label(db_session, repo, older):
    repo.max_comments_per_hour = 1
    db_session.add(BotAction(issue_id=older.id, delivery_id="d-old", action_type="comment", payload={}, dry_run=True))
    db_session.flush()
    event = make_event(db_session)
    run(db_session, event)
    new = [row for row in actions(db_session) if row.delivery_id == "d-1"]
    assert [row.action_type for row in new] == ["label"]


def test_live_mode_is_still_recorded_as_dry_run(db_session, repo, older):
    repo.mode = "live"
    event = make_event(db_session)
    run(db_session, event)
    rows = actions(db_session)
    assert len(rows) == 2
    assert all(row.dry_run for row in rows)


def test_the_same_delivery_twice_records_each_action_once(db_session, repo, older):
    event = make_event(db_session)
    run(db_session, event)
    run(db_session, event)
    assert len(actions(db_session)) == 2


def test_an_error_after_the_issue_is_stored_leaves_no_rows_behind(db_session, repo, older):
    event = make_event(db_session)
    with pytest.raises(RuntimeError):
        with db_session.begin_nested():
            run(db_session, event, labeler=BrokenLabeler())
    assert db_session.scalar(select(func.count()).select_from(Issue).where(Issue.number == 10)) == 0
    assert actions(db_session) == []
