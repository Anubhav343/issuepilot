"""Tests for prepare_issue against the migrated test database: upsert, cleaning, prediction, candidates and permanent errors."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sqlalchemy import func, select

from services.common.db.models import DuplicateCandidate, Issue, Prediction, Repo
from services.triage.store import prepare_issue
from services.worker.worker import PermanentError

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
LABEL = "test-embedder"


def unit(*values):
    vector = np.zeros(384)
    for position, value in enumerate(values):
        vector[position] = value
    return (vector / np.linalg.norm(vector)).tolist()


class FakeEmbedder:
    label = LABEL

    def __init__(self, vector=None):
        self.vector = vector or unit(1, 0)
        self.seen = []

    def embed(self, title, body):
        self.seen.append((title, body))
        return self.vector


class FakeLabeler:
    name = "issuepilot-labeler"
    version = "1"

    def predict(self, title, body):
        return {"bug": 0.7, "feature": 0.2, "question": 0.1}


def payload(number=10, title="Crash on save", body="It closes", github_id=555, created="2026-02-01T00:00:00Z"):
    return {
        "action": "opened",
        "issue": {"number": number, "title": title, "body": body, "created_at": created},
        "repository": {"id": github_id},
    }


@pytest.fixture
def repo(db_session):
    repo = Repo(github_id=555, full_name="a/one")
    db_session.add(repo)
    db_session.flush()
    return repo


def add_older(session, repo, number, days, vector, title="Older"):
    issue = Issue(
        repo_id=repo.id,
        number=number,
        title=title,
        body="old body",
        created_at=START + timedelta(days=days),
        embedding=vector,
        embedding_model="test",
    )
    session.add(issue)
    session.flush()
    return issue


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_new_issue_is_stored_with_its_vector(db_session, repo):
    prepared = prepare_issue(db_session, payload(), FakeEmbedder(), FakeLabeler())
    issue = prepared.issue
    assert (issue.repo_id, issue.number, issue.title, issue.body, issue.state) == (repo.id, 10, "Crash on save", "It closes", "open")
    assert issue.created_at == datetime(2026, 2, 1, tzinfo=timezone.utc)
    assert issue.embedding_model == LABEL
    assert issue.embedding is not None


def test_second_delivery_updates_the_same_row(db_session, repo):
    first = prepare_issue(db_session, payload(title="Old title"), FakeEmbedder(), FakeLabeler()).issue
    second = prepare_issue(db_session, payload(title="New title"), FakeEmbedder(), FakeLabeler()).issue
    assert second.id == first.id
    assert second.title == "New title"
    assert count(db_session, Issue) == 1


def test_nul_characters_are_removed(db_session, repo):
    embedder = FakeEmbedder()
    issue = prepare_issue(db_session, payload(title="Cra\x00sh", body="a\x00b"), embedder, FakeLabeler()).issue
    assert (issue.title, issue.body) == ("Crash", "ab")
    assert embedder.seen == [("Crash", "ab")]


def test_null_body_is_kept_as_null(db_session, repo):
    prepared = prepare_issue(db_session, payload(body=None), FakeEmbedder(), FakeLabeler())
    assert prepared.issue.body is None


def test_prediction_is_saved_and_a_rerun_replaces_it(db_session, repo):
    for _ in range(2):
        prepared = prepare_issue(db_session, payload(), FakeEmbedder(), FakeLabeler())
    row = db_session.scalars(select(Prediction)).one()
    assert (row.issue_id, row.model_name, row.model_version) == (prepared.issue.id, "issuepilot-labeler", "1")
    assert (row.predicted_label, row.confidence) == ("bug", pytest.approx(0.7))
    assert prepared.probabilities["bug"] == 0.7


def test_candidates_are_older_issues_closest_first_and_a_rerun_replaces_them(db_session, repo):
    close = add_older(db_session, repo, 1, 0, unit(1, 0.1), title="Close")
    far = add_older(db_session, repo, 2, 1, unit(0, 1), title="Far")
    for _ in range(2):
        prepared = prepare_issue(db_session, payload(), FakeEmbedder(), FakeLabeler())
    assert [c.issue_id for c in prepared.candidates] == [close.id, far.id]
    assert prepared.candidates[0].title == "Close"
    assert prepared.candidates[0].body == "old body"
    assert prepared.candidates[0].similarity > prepared.candidates[1].similarity
    stored = db_session.scalars(select(DuplicateCandidate).order_by(DuplicateCandidate.similarity.desc())).all()
    assert [s.candidate_issue_id for s in stored] == [close.id, far.id]


def test_a_first_issue_has_no_candidates(db_session, repo):
    assert prepare_issue(db_session, payload(), FakeEmbedder(), FakeLabeler()).candidates == []
    assert count(db_session, DuplicateCandidate) == 0


def test_unregistered_repository_is_a_permanent_error(db_session):
    with pytest.raises(PermanentError, match="not registered"):
        prepare_issue(db_session, payload(github_id=999), FakeEmbedder(), FakeLabeler())


def test_payload_without_an_issue_number_is_a_permanent_error(db_session, repo):
    broken = payload()
    del broken["issue"]["number"]
    with pytest.raises(PermanentError, match="usable issue"):
        prepare_issue(db_session, broken, FakeEmbedder(), FakeLabeler())
