"""Saves one webhook delivery as a webhook_events row, once per delivery id.
Links the row to a known repo when the payload names one; an unknown repo leaves repo_id empty.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from services.common.db.models import Repo, WebhookEvent


def save_event(session: Session, delivery_id: str, event_type: str, payload: dict[str, Any]) -> bool:
    repository = payload.get("repository")
    github_id = repository.get("id") if isinstance(repository, dict) else None
    repo_id = None
    if isinstance(github_id, int):
        repo_id = session.scalar(select(Repo.id).where(Repo.github_id == github_id))

    statement = (
        insert(WebhookEvent)
        .values(delivery_id=delivery_id, event_type=event_type, repo_id=repo_id, payload=payload)
        .on_conflict_do_nothing(index_elements=["delivery_id"])  # the unique constraint makes check and insert one atomic step
        .returning(WebhookEvent.id)
    )
    inserted = session.execute(statement).scalar_one_or_none()
    session.commit()
    return inserted is not None
