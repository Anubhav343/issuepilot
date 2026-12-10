
from datetime import datetime, timezone

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from services.common.db.base import Base
from services.common.db.models import (
    BotAction,
    DuplicateCandidate,
    Issue,
    Repo,
    WebhookEvent,
)


def make_repo(**overrides) -> Repo:
    values = {"github_id": 1, "full_name": "someone/project"}
    values.update(overrides)
    return Repo(**values)


def make_issue(repo: Repo, number: int = 1, **overrides) -> Issue:
    values = {
        "repo_id": repo.id,
        "number": number,
        "title": "Something is broken",
        "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return Issue(**values)


def test_repo_can_be_saved_and_read_back_with_its_defaults(db_session):
    db_session.add(make_repo())
    db_session.flush()

    repo = db_session.query(Repo).one()
    assert repo.full_name == "someone/project"
    assert repo.mode == "dry_run"
    assert repo.duplicate_threshold == pytest.approx(0.95)
    assert repo.label_threshold is None
    assert repo.kill_switch is False
    assert repo.max_comments_per_hour == 5
    assert repo.created_at is not None


def test_repo_with_an_unknown_mode_is_rejected(db_session):
    db_session.add(make_repo(mode="yolo"))
    with pytest.raises(IntegrityError, match="ck_repos_mode_valid"):
        db_session.flush()


def test_same_delivery_id_cannot_be_stored_twice(db_session):
    def event():
        return WebhookEvent(
            delivery_id="abc-123", event_type="issues", payload={"action": "opened"}
        )

    db_session.add(event())
    db_session.flush()
    db_session.add(event())
    with pytest.raises(IntegrityError, match="uq_webhook_events_delivery_id"):
        db_session.flush()


def test_webhook_event_without_a_repo_is_allowed(db_session):
    db_session.add(
        WebhookEvent(delivery_id="ping-1", event_type="ping", payload={})
    )
    db_session.flush()
    assert db_session.query(WebhookEvent).one().status == "received"


def test_issue_for_a_missing_repo_is_rejected(db_session):
    db_session.add(
        Issue(
            repo_id=999_999,
            number=1,
            title="Orphan",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    with pytest.raises(IntegrityError, match="fk_issues_repo_id_repos"):
        db_session.flush()


def test_issue_number_is_unique_inside_a_repo_but_not_across_repos(db_session):
    first = make_repo(github_id=1, full_name="a/one")
    second = make_repo(github_id=2, full_name="b/two")
    db_session.add_all([first, second])
    db_session.flush()

    db_session.add_all([make_issue(first, 7), make_issue(second, 7)])
    db_session.flush()
    db_session.add(make_issue(first, 7))
    with pytest.raises(IntegrityError, match="uq_issues_repo_id_number"):
        db_session.flush()


def test_issue_with_an_unknown_state_is_rejected(db_session):
    repo = make_repo()
    db_session.add(repo)
    db_session.flush()
    db_session.add(make_issue(repo, state="banana"))
    with pytest.raises(IntegrityError, match="ck_issues_state_valid"):
        db_session.flush()


def test_issue_cannot_be_its_own_duplicate(db_session):
    repo = make_repo()
    db_session.add(repo)
    db_session.flush()
    issue = make_issue(repo)
    db_session.add(issue)
    db_session.flush()

    db_session.add(
        DuplicateCandidate(
            issue_id=issue.id, candidate_issue_id=issue.id, similarity=1.0
        )
    )
    with pytest.raises(IntegrityError, match="ck_duplicate_candidates_not_self"):
        db_session.flush()


def test_bot_cannot_record_a_close_action(db_session):
    repo = make_repo()
    db_session.add(repo)
    db_session.flush()
    issue = make_issue(repo)
    db_session.add(issue)
    db_session.flush()

    db_session.add(
        BotAction(
            issue_id=issue.id, delivery_id="d1", action_type="close", payload={}
        )
    )
    with pytest.raises(IntegrityError, match="ck_bot_actions_action_type_valid"):
        db_session.flush()


def test_bot_action_defaults_to_a_dry_run(db_session):
    repo = make_repo()
    db_session.add(repo)
    db_session.flush()
    issue = make_issue(repo)
    db_session.add(issue)
    db_session.flush()

    db_session.add(
        BotAction(
            issue_id=issue.id, delivery_id="d1", action_type="comment", payload={}
        )
    )
    db_session.flush()
    action = db_session.query(BotAction).one()
    assert action.dry_run is True
    assert action.github_object_id is None


def test_migrations_match_the_models(migrated_engine, alembic_cfg):
    command.check(alembic_cfg)


def test_upgrade_downgrade_upgrade_works(migrated_engine, alembic_cfg):
    expected = set(Base.metadata.tables)
    config = alembic_cfg

    def tables() -> set[str]:
        return set(inspect(migrated_engine).get_table_names()) - {"alembic_version"}

    assert tables() == expected
    try:
        command.downgrade(config, "base")
        assert tables() == set()
    finally:
        command.upgrade(config, "head")
    assert tables() == expected
