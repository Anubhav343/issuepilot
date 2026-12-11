"""Tests for find_similar against the migrated test database: ordering, repo and date filters, limit, errors and session settings."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sqlalchemy import text

from services.common.db.models import Issue, Repo
from services.common.db.similar import find_similar

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def unit(*values):
    vector = np.zeros(384)
    for position, value in enumerate(values):
        vector[position] = value
    return (vector / np.linalg.norm(vector)).tolist()


def add_repo(session, github_id, name):
    repo = Repo(github_id=github_id, full_name=name)
    session.add(repo)
    session.flush()
    return repo


def add_issue(session, repo, number, days, embedding):
    issue = Issue(
        repo_id=repo.id,
        number=number,
        title=f"Issue {number}",
        created_at=START + timedelta(days=days),
        embedding=embedding,
        embedding_model="test",
    )
    session.add(issue)
    session.flush()
    return issue


def test_older_issues_of_the_same_repo_come_back_closest_first(db_session):
    repo = add_repo(db_session, 1, "a/one")
    exact = add_issue(db_session, repo, 1, 0, unit(1, 0))
    near = add_issue(db_session, repo, 2, 1, unit(1, 0.3))
    far = add_issue(db_session, repo, 3, 2, unit(0, 1))
    query = add_issue(db_session, repo, 4, 3, unit(1, 0))

    found = find_similar(db_session, query.id)

    assert [f.issue_id for f in found] == [exact.id, near.id, far.id]
    assert found[0].similarity == pytest.approx(1.0)
    assert found[1].similarity == pytest.approx(1 / np.sqrt(1.09))
    assert found[2].similarity == pytest.approx(0.0)


def test_the_issue_itself_is_never_returned(db_session):
    repo = add_repo(db_session, 1, "a/one")
    add_issue(db_session, repo, 1, 0, unit(1, 0))
    query = add_issue(db_session, repo, 2, 1, unit(1, 0))

    assert query.id not in [f.issue_id for f in find_similar(db_session, query.id)]


def test_newer_issues_are_not_candidates(db_session):
    repo = add_repo(db_session, 1, "a/one")
    query = add_issue(db_session, repo, 1, 1, unit(1, 0))
    add_issue(db_session, repo, 2, 5, unit(1, 0))

    assert find_similar(db_session, query.id) == []


def test_same_second_issues_are_ordered_by_number(db_session):
    repo = add_repo(db_session, 1, "a/one")
    lower = add_issue(db_session, repo, 1, 1, unit(1, 0))
    query = add_issue(db_session, repo, 2, 1, unit(1, 0))
    higher = add_issue(db_session, repo, 3, 1, unit(1, 0))

    assert [f.issue_id for f in find_similar(db_session, query.id)] == [lower.id]
    assert [f.issue_id for f in find_similar(db_session, lower.id)] == []
    assert {f.issue_id for f in find_similar(db_session, higher.id)} == {lower.id, query.id}


def test_issues_of_other_repos_are_not_candidates(db_session):
    mine = add_repo(db_session, 1, "a/one")
    other = add_repo(db_session, 2, "b/two")
    add_issue(db_session, other, 1, 0, unit(1, 0))
    query = add_issue(db_session, mine, 1, 1, unit(1, 0))

    assert find_similar(db_session, query.id) == []


def test_limit_keeps_only_the_closest(db_session):
    repo = add_repo(db_session, 1, "a/one")
    closest = add_issue(db_session, repo, 1, 0, unit(1, 0))
    add_issue(db_session, repo, 2, 1, unit(1, 1))
    add_issue(db_session, repo, 3, 2, unit(0, 1))
    query = add_issue(db_session, repo, 4, 3, unit(1, 0))

    found = find_similar(db_session, query.id, limit=1)

    assert [f.issue_id for f in found] == [closest.id]


def test_issue_without_an_embedding_raises(db_session):
    repo = add_repo(db_session, 1, "a/one")
    issue = add_issue(db_session, repo, 1, 0, None)

    with pytest.raises(ValueError, match="no embedding"):
        find_similar(db_session, issue.id)


def test_unknown_issue_raises(db_session):
    with pytest.raises(ValueError, match="does not exist"):
        find_similar(db_session, 999_999)


def test_search_settings_are_applied_to_the_transaction(db_session):
    repo = add_repo(db_session, 1, "a/one")
    query = add_issue(db_session, repo, 1, 0, unit(1, 0))

    find_similar(db_session, query.id, ef_search=77)

    assert db_session.execute(text("SHOW hnsw.ef_search")).scalar() == "77"
    assert db_session.execute(text("SHOW hnsw.iterative_scan")).scalar() == "relaxed_order"
