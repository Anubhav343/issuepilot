"""DDL-level tests of the ORM models: compiled CREATE TABLE text, names, defaults and indexes, with no database needed."""

from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from services.common.db.base import Base
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.common.db.models import (
    BotAction,
    DuplicateCandidate,
    Feedback,
    FailedJob,
    Issue,
    Prediction,
    Repo,
    WebhookEvent,
)


def ddl(model) -> str:
    return str(CreateTable(model.__table__).compile(dialect=postgresql.dialect()))


def repos_ddl() -> str:
    return ddl(Repo)


def test_repos_table_is_registered_on_base():
    assert "repos" in Base.metadata.tables


def test_repos_has_the_planned_columns():
    expected = {
        "id",
        "github_id",
        "full_name",
        "installation_id",
        "mode",
        "duplicate_threshold",
        "label_threshold",
        "kill_switch",
        "max_comments_per_hour",
        "created_at",
    }
    assert expected == set(Repo.__table__.columns.keys())


def test_constraints_get_predictable_names():
    text = repos_ddl()
    assert "CONSTRAINT pk_repos PRIMARY KEY (id)" in text
    assert "CONSTRAINT uq_repos_github_id UNIQUE (github_id)" in text
    assert "CONSTRAINT uq_repos_full_name UNIQUE (full_name)" in text
    assert "CONSTRAINT ck_repos_mode_valid CHECK (mode IN ('dry_run', 'live'))" in text


def test_timestamps_keep_their_time_zone():
    assert "created_at TIMESTAMP WITH TIME ZONE" in repos_ddl()


def test_mode_defaults_to_dry_run():
    assert "DEFAULT 'dry_run'" in repos_ddl()


def test_engine_and_session_are_created_without_connecting():
    engine = make_engine("postgresql+psycopg://u:p@127.0.0.1:1/x")
    assert engine.url.database == "x"
    session = make_session_factory(engine)()
    assert isinstance(session, Session)
    session.close()
    engine.dispose()


def test_webhook_events_and_issues_are_registered_on_base():
    assert {"webhook_events", "issues"} <= set(Base.metadata.tables)


def test_webhook_events_delivery_id_is_unique():
    text = ddl(WebhookEvent)
    assert "CONSTRAINT uq_webhook_events_delivery_id UNIQUE (delivery_id)" in text


def test_webhook_events_payload_is_jsonb():
    assert "payload JSONB NOT NULL" in ddl(WebhookEvent)


def test_webhook_events_status_is_limited_to_known_words():
    text = ddl(WebhookEvent)
    assert "CONSTRAINT ck_webhook_events_status_valid CHECK (status IN (" in text


def test_webhook_events_point_at_repos():
    text = ddl(WebhookEvent)
    assert (
        "CONSTRAINT fk_webhook_events_repo_id_repos "
        "FOREIGN KEY(repo_id) REFERENCES repos (id)"
    ) in text


def test_issue_number_is_unique_per_repo():
    text = ddl(Issue)
    assert "CONSTRAINT uq_issues_repo_id_number UNIQUE (repo_id, number)" in text


def test_issue_state_is_open_or_closed():
    text = ddl(Issue)
    assert "CONSTRAINT ck_issues_state_valid CHECK (state IN ('open', 'closed'))" in text


def test_issues_have_a_repo_and_state_index():
    names = {index.name for index in Issue.__table__.indexes}
    assert "ix_issues_repo_id_state" in names


def test_issue_times_keep_their_time_zone():
    text = ddl(Issue)
    assert "created_at TIMESTAMP WITH TIME ZONE NOT NULL" in text
    assert "closed_at TIMESTAMP WITH TIME ZONE" in text


def test_issue_embedding_is_a_nullable_384_number_vector():
    text = ddl(Issue)
    assert "embedding VECTOR(384)," in text
    assert "embedding_model VARCHAR," in text


def test_issues_have_an_hnsw_cosine_index_on_the_embedding():
    index = next(i for i in Issue.__table__.indexes if i.name == "ix_issues_embedding_hnsw")
    assert index.dialect_options["postgresql"]["using"] == "hnsw"
    assert index.dialect_options["postgresql"]["with"] == {"m": 16, "ef_construction": 64}
    assert index.dialect_options["postgresql"]["ops"] == {"embedding": "vector_cosine_ops"}


def test_group_two_tables_are_registered_on_base():
    assert {"predictions", "duplicate_candidates", "bot_actions"} <= set(
        Base.metadata.tables
    )


def test_predictions_point_at_issues():
    text = ddl(Prediction)
    assert (
        "CONSTRAINT fk_predictions_issue_id_issues "
        "FOREIGN KEY(issue_id) REFERENCES issues (id)"
    ) in text


def test_duplicate_candidates_have_two_distinct_foreign_keys_to_issues():
    text = ddl(DuplicateCandidate)
    assert "CONSTRAINT fk_duplicate_candidates_issue_id_issues " in text
    assert "CONSTRAINT fk_duplicate_candidates_candidate_issue_id_issues " in text


def test_duplicate_pair_is_unique_and_never_self():
    text = ddl(DuplicateCandidate)
    assert (
        "CONSTRAINT uq_duplicate_candidates_issue_id_candidate_issue_id "
        "UNIQUE (issue_id, candidate_issue_id)"
    ) in text
    assert (
        "CONSTRAINT ck_duplicate_candidates_not_self "
        "CHECK (issue_id <> candidate_issue_id)"
    ) in text


def test_bot_actions_allow_only_comment_and_label():
    text = ddl(BotAction)
    assert (
        "CONSTRAINT ck_bot_actions_action_type_valid "
        "CHECK (action_type IN ('comment', 'label'))"
    ) in text


def test_bot_actions_default_to_dry_run():
    text = ddl(BotAction)
    assert "dry_run BOOLEAN DEFAULT true NOT NULL" in text
    assert "payload JSONB NOT NULL" in text


def test_group_three_tables_are_registered_on_base():
    assert {"feedback", "failed_jobs"} <= set(Base.metadata.tables)


def test_feedback_points_at_bot_actions():
    text = ddl(Feedback)
    assert (
        "CONSTRAINT fk_feedback_bot_action_id_bot_actions "
        "FOREIGN KEY(bot_action_id) REFERENCES bot_actions (id)"
    ) in text


def test_feedback_signal_is_positive_or_negative():
    text = ddl(Feedback)
    assert (
        "CONSTRAINT ck_feedback_signal_valid "
        "CHECK (signal IN ('positive', 'negative'))"
    ) in text


def test_failed_jobs_have_no_foreign_keys():
    assert not FailedJob.__table__.foreign_keys


def test_failed_jobs_keep_args_as_jsonb_and_delivery_id_optional():
    text = ddl(FailedJob)
    assert "args JSONB NOT NULL" in text
    assert "delivery_id VARCHAR," in text
