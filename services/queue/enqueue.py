"""Puts webhook_events rows on the queue and marks them queued, and re-enqueues rows nothing picked up.
The database row is the source of truth: a failed push leaves the row received, and a later sweep tries again.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from services.common.db.models import WebhookEvent
from services.queue.jobs import Job, JobQueue


def enqueue_event(session: Session, queue: JobQueue, event_id: int) -> None:
    queue.push(Job(event_id))
    session.execute(
        update(WebhookEvent)
        .where(WebhookEvent.id == event_id, WebhookEvent.status == "received")  
        .values(status="queued")
    )
    session.commit()


def requeue_stale(
    session: Session,
    queue: JobQueue,
    status: str,
    older_than_seconds: float,
    now: datetime | None = None,
) -> int:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(seconds=older_than_seconds)
    event_ids = session.scalars(
        select(WebhookEvent.id)
        .where(WebhookEvent.status == status, WebhookEvent.received_at < cutoff)
        .order_by(WebhookEvent.id)
    ).all()
    for event_id in event_ids:
        if status == "received":
            enqueue_event(session, queue, event_id)
        else:
            queue.push(Job(event_id))
    return len(event_ids)
