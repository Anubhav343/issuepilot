"""Tests for enqueueing webhook events and re-enqueueing stale rows, against the test database and test Redis."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from services.common.db.models import WebhookEvent
from services.queue.enqueue import enqueue_event, requeue_stale
from services.queue.jobs import JOBS, Job


def make_event(session, delivery="d-1", status="received", age_seconds=0):
    event = WebhookEvent(
        delivery_id=delivery,
        event_type="issues",
        payload={"action": "opened"},
        status=status,
    )
    session.add(event)
    session.flush()
    session.execute(
        update(WebhookEvent)
        .where(WebhookEvent.id == event.id)
        .values(received_at=datetime.now(timezone.utc) - timedelta(seconds=age_seconds))
    )
    session.commit()
    return event.id


def status_of(session, event_id):
    session.expire_all()
    return session.get(WebhookEvent, event_id).status


def test_enqueue_pushes_the_job_and_marks_the_row_queued(session, queue):
    event_id = make_event(session)
    enqueue_event(session, queue, event_id)
    assert status_of(session, event_id) == "queued"
    assert Job.decode(queue.client.lindex(JOBS, 0)) == Job(event_id)


def test_enqueue_does_not_overwrite_a_finished_status(session, queue):
    event_id = make_event(session, status="processed")
    enqueue_event(session, queue, event_id)
    assert status_of(session, event_id) == "processed"


def test_requeue_stale_enqueues_only_old_received_rows(session, queue):
    old = make_event(session, "d-old", age_seconds=300)
    fresh = make_event(session, "d-new", age_seconds=1)
    assert requeue_stale(session, queue, "received", 60) == 1
    assert status_of(session, old) == "queued"
    assert status_of(session, fresh) == "received"
    assert queue.client.llen(JOBS) == 1


def test_requeue_stale_pushes_old_queued_rows_without_changing_them(session, queue):
    event_id = make_event(session, status="queued", age_seconds=3600)
    assert requeue_stale(session, queue, "queued", 600) == 1
    assert status_of(session, event_id) == "queued"
    assert Job.decode(queue.client.lindex(JOBS, 0)) == Job(event_id)


def test_requeue_stale_ignores_finished_rows(session, queue):
    make_event(session, status="processed", age_seconds=3600)
    assert requeue_stale(session, queue, "received", 60) == 0
    assert queue.client.llen(JOBS) == 0
