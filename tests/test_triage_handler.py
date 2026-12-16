"""Tests for TriageHandler against the migrated test database and a fake GitHub: dry-run, live posting, switches, repeats and errors."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sqlalchemy import func, select

from services.common.db.models import BotAction, Issue, Prediction, Repo, WebhookEvent
from services.github.client import GitHubError
from services.triage.handler import TriageHandler
from services.worker.worker import PermanentError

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


class FakeGitHub:
    def __init__(self):
        self.comments = []
        self.labels = []
        self.comment_error = None
        self.label_error = None

    def post_comment(self, installation_id, full_name, number, body):
        if self.comment_error:
            raise self.comment_error
        self.comments.append((installation_id, full_name, number, body))
        return {"id": 777, "html_url": "https://github.com/a/one/issues/10#issuecomment-777"}

    def add_labels(self, installation_id, full_name, number, labels):
        if self.label_error:
            raise self.label_error
        self.labels.append((installation_id, full_name, number, labels))
        return labels


@pytest.fixture
def repo(db_session):
    repo = Repo(github_id=555, full_name="a/one", label_threshold=0.5)
    db_session.add(repo)
    db_session.flush()
    return repo


@pytest.fixture
def live_repo(repo, db_session):
    repo.mode = "live"
    repo.installation_id = 42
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


def run(session, event, vector=None, labeler=None, github=None):
    TriageHandler(FakeEmbedder(vector or unit(1, 0)), labeler or FakeLabeler(), github)(event)


def test_a_duplicate_comment_and_a_label_are_recorded_as_dry_run(db_session, repo, older):
    event = make_event(db_session)
    run(db_session, event)
    rows = {row.action_type: row for row in actions(db_session)}
    assert set(rows) == {"comment", "label"}
    assert all(row.dry_run and row.delivery_id == "d-1" for row in rows.values())
    assert rows["comment"].payload["duplicate_of"] == 1
    assert "#1" in rows["comment"].payload["body"]
    assert rows["label"].payload["label"] == "bug"


def test_dry_run_mode_never_calls_github(db_session, repo, older):
    github = FakeGitHub()
    run(db_session, make_event(db_session), github=github)
    assert github.comments == [] and github.labels == []
    assert all(row.dry_run and row.github_object_id is None for row in actions(db_session))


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


def test_kill_switch_posts_nothing_in_live_mode(db_session, live_repo, older):
    live_repo.kill_switch = True
    github = FakeGitHub()
    run(db_session, make_event(db_session), github=github)
    assert github.comments == [] and github.labels == []
    assert actions(db_session) == []


def test_hourly_cap_skips_the_comment_but_not_the_label(db_session, repo, older):
    repo.max_comments_per_hour = 1
    db_session.add(BotAction(issue_id=older.id, delivery_id="d-old", action_type="comment", payload={}, dry_run=True))
    db_session.flush()
    event = make_event(db_session)
    run(db_session, event)
    new = [row for row in actions(db_session) if row.delivery_id == "d-1"]
    assert [row.action_type for row in new] == ["label"]


def test_hourly_cap_blocks_a_live_comment_but_not_the_label(db_session, live_repo, older):
    live_repo.max_comments_per_hour = 1
    db_session.add(BotAction(issue_id=older.id, delivery_id="d-old", action_type="comment", payload={}, dry_run=False))
    db_session.flush()
    github = FakeGitHub()
    run(db_session, make_event(db_session), github=github)
    assert github.comments == []
    assert github.labels == [(42, "a/one", 10, ["bug"])]


def test_live_mode_posts_and_records_what_was_sent(db_session, live_repo, older):
    github = FakeGitHub()
    run(db_session, make_event(db_session), github=github)
    assert github.labels == [(42, "a/one", 10, ["bug"])]
    assert len(github.comments) == 1
    assert github.comments[0][:3] == (42, "a/one", 10) and "#1" in github.comments[0][3]
    rows = {row.action_type: row for row in actions(db_session)}
    assert not rows["label"].dry_run and rows["label"].payload["github_label"] == "bug"
    assert rows["label"].payload["label"] == "bug"
    assert not rows["comment"].dry_run and rows["comment"].github_object_id == 777
    assert rows["comment"].payload["html_url"].endswith("issuecomment-777")


def test_a_feature_label_is_posted_as_enhancement(db_session, live_repo, older):
    class FeatureLabeler(FakeLabeler):
        def predict(self, title, body):
            return {"bug": 0.1, "feature": 0.85, "question": 0.05}

    github = FakeGitHub()
    run(db_session, make_event(db_session), vector=unit(0, 1), labeler=FeatureLabeler(), github=github)
    assert github.labels == [(42, "a/one", 10, ["enhancement"])]
    row = actions(db_session)[0]
    assert row.payload["label"] == "feature" and row.payload["github_label"] == "enhancement"


def test_the_same_delivery_twice_records_and_posts_each_action_once(db_session, live_repo, older):
    github = FakeGitHub()
    event = make_event(db_session)
    run(db_session, event, github=github)
    run(db_session, event, github=github)
    assert len(actions(db_session)) == 2
    assert len(github.comments) == 1 and len(github.labels) == 1


def test_a_failed_comment_is_retried_without_repeating_the_label(db_session, live_repo, older):
    github = FakeGitHub()
    github.comment_error = GitHubError(500, "POST", "/comments")
    event = make_event(db_session)
    with pytest.raises(GitHubError):
        run(db_session, event, github=github)
    assert [row.action_type for row in actions(db_session)] == ["label"]
    github.comment_error = None
    run(db_session, event, github=github)
    assert len(github.labels) == 1 and len(github.comments) == 1
    assert [row.action_type for row in actions(db_session)] == ["label", "comment"]


def test_a_rejected_request_is_a_permanent_error(db_session, live_repo, older):
    github = FakeGitHub()
    github.label_error = GitHubError(422, "POST", "/labels")
    with pytest.raises(PermanentError, match="422"):
        run(db_session, make_event(db_session), github=github)
    assert actions(db_session) == []


def test_a_live_repo_without_an_installation_or_a_client_is_a_permanent_error(db_session, live_repo, older):
    event = make_event(db_session)
    live_repo.installation_id = None
    with pytest.raises(PermanentError, match="no GitHub installation"):
        run(db_session, event, github=FakeGitHub())
    live_repo.installation_id = 42
    with pytest.raises(PermanentError, match="no GitHub installation"):
        run(db_session, event, github=None)
    assert actions(db_session) == []


def test_an_error_after_the_issue_is_stored_leaves_no_rows_behind(db_session, repo, older):
    event = make_event(db_session)
    with pytest.raises(RuntimeError):
        with db_session.begin_nested():
            run(db_session, event, labeler=BrokenLabeler())
    assert db_session.scalar(select(func.count()).select_from(Issue).where(Issue.number == 10)) == 0
    assert actions(db_session) == []
