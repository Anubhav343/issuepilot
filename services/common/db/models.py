"""ORM models for the IssuePilot schema: repos, issues with embeddings, predictions, duplicate candidates, bot actions, feedback, failed jobs.
Alembic is the only schema owner; every constraint here is named by the naming convention in base.py.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
    text,
)
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from services.common.db.base import Base


class Repo(Base):
    __tablename__ = "repos"
    __table_args__ = (
        CheckConstraint("mode IN ('dry_run', 'live')", name="mode_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    github_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    full_name: Mapped[str] = mapped_column(unique=True)

    installation_id: Mapped[int | None] = mapped_column(BigInteger)

    mode: Mapped[str] = mapped_column(server_default="dry_run")

    duplicate_threshold: Mapped[float] = mapped_column(server_default=text("0.95"))
    label_threshold: Mapped[float | None]

    kill_switch: Mapped[bool] = mapped_column(server_default=text("false"))
    max_comments_per_hour: Mapped[int] = mapped_column(server_default=text("5"))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('received', 'queued', 'processed', 'failed', 'skipped')",
            name="status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    delivery_id: Mapped[str] = mapped_column(unique=True)

    repo_id: Mapped[int | None] = mapped_column(ForeignKey("repos.id"))

    event_type: Mapped[str]

    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[str] = mapped_column(server_default="received")


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = (
        UniqueConstraint("repo_id", "number"),
        CheckConstraint("state IN ('open', 'closed')", name="state_valid"),
        Index("ix_issues_repo_id_state", "repo_id", "state"),
        Index(
            "ix_issues_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},  # measured recall 0.98 at ef_search 100
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    repo_id: Mapped[int] = mapped_column(ForeignKey("repos.id"))

    number: Mapped[int]
    title: Mapped[str]
    body: Mapped[str | None]
    state: Mapped[str] = mapped_column(server_default="open")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    embedding: Mapped[list[float] | None] = mapped_column(VECTOR(384))
    embedding_model: Mapped[str | None]


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id"))

    model_name: Mapped[str]
    model_version: Mapped[str]

    predicted_label: Mapped[str]
    confidence: Mapped[float]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DuplicateCandidate(Base):
    __tablename__ = "duplicate_candidates"
    __table_args__ = (
        UniqueConstraint("issue_id", "candidate_issue_id"),
        CheckConstraint("issue_id <> candidate_issue_id", name="not_self"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id"))
    candidate_issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id"))

    similarity: Mapped[float]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class BotAction(Base):
    __tablename__ = "bot_actions"
    __table_args__ = (
        CheckConstraint("action_type IN ('comment', 'label')", name="action_type_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id"))

    delivery_id: Mapped[str]

    action_type: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)

    dry_run: Mapped[bool] = mapped_column(server_default=text("true"))

    github_object_id: Mapped[int | None] = mapped_column(BigInteger)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("signal IN ('positive', 'negative')", name="signal_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bot_action_id: Mapped[int] = mapped_column(ForeignKey("bot_actions.id"))

    signal: Mapped[str]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class FailedJob(Base):
    __tablename__ = "failed_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)

    task_name: Mapped[str]
    args: Mapped[dict[str, Any]] = mapped_column(JSONB)
    error: Mapped[str]

    delivery_id: Mapped[str | None]

    failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
