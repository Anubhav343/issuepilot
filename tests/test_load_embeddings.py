"""Tests for the embedding loader: alignment checks, test-database refusal, upsert loading and repo creation."""

import numpy as np
import pytest
from sqlalchemy import func, select

from services.common.db.load_embeddings import (
    check_alignment,
    check_development_database,
    get_or_create_repo,
    load_issues,
    model_label,
)
from services.common.db.models import Issue


def pool_rows(count=3):
    return [
        {
            "number": 100 + i,
            "title": f"Issue {i}",
            "body": "text with a NUL\x00 inside" if i == 0 else "",
            "created_at": f"2026-01-0{i + 1}T10:00:00Z",
            "state": "open" if i % 2 == 0 else "closed",
        }
        for i in range(count)
    ]


def unit_vectors(count=3):
    vectors = np.zeros((count, 384), dtype=np.float32)
    for i in range(count):
        vectors[i, i] = 1.0
    return vectors


def test_alignment_passes_when_numbers_match():
    check_alignment(pool_rows(), np.array([100, 101, 102]))


def test_alignment_fails_when_an_issue_number_differs():
    with pytest.raises(ValueError, match="row 1"):
        check_alignment(pool_rows(), np.array([100, 999, 102]))


def test_alignment_fails_when_the_counts_differ():
    with pytest.raises(ValueError, match="3 pool rows but 2 vectors"):
        check_alignment(pool_rows(), np.array([100, 101]))


def test_the_loader_refuses_a_test_database():
    with pytest.raises(RuntimeError, match="test database"):
        check_development_database("postgresql+psycopg://u:p@127.0.0.1:5432/issuepilot_test")
    check_development_database("postgresql+psycopg://u:p@127.0.0.1:5432/issuepilot")


def test_model_label_records_the_text_setup():
    meta = {"model_id": "BAAI/bge-small-en-v1.5", "strip_template": True}
    assert model_label(meta) == "BAAI/bge-small-en-v1.5+template-stripped"
    meta["strip_template"] = False
    assert model_label(meta) == "BAAI/bge-small-en-v1.5"


def test_issues_are_loaded_with_their_vectors(db_session):
    repo = get_or_create_repo(db_session, 41881900, "owner/project")
    written = load_issues(db_session, repo.id, pool_rows(), unit_vectors(), "test-model", batch_size=2)
    assert written == 3

    issues = {i.number: i for i in db_session.scalars(select(Issue)).all()}
    assert set(issues) == {100, 101, 102}
    assert issues[100].body == "text with a NUL inside"
    assert issues[101].state == "closed"
    assert issues[101].embedding_model == "test-model"
    assert list(issues[101].embedding)[1] == pytest.approx(1.0)
    assert list(issues[102].embedding)[2] == pytest.approx(1.0)


def test_loading_twice_does_not_duplicate_issues(db_session):
    repo = get_or_create_repo(db_session, 41881900, "owner/project")
    load_issues(db_session, repo.id, pool_rows(), unit_vectors(), "test-model")
    load_issues(db_session, repo.id, pool_rows(), unit_vectors(), "test-model")
    assert db_session.scalar(select(func.count()).select_from(Issue)) == 3


def test_the_repo_is_created_once(db_session):
    first = get_or_create_repo(db_session, 7, "owner/project")
    second = get_or_create_repo(db_session, 7, "owner/project")
    assert first.id == second.id
