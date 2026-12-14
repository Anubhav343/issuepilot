"""Tests for the queue worker: outcomes, repeats, retries, failures and recovery, against the test database and test Redis."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from services.common.db.models import FailedJob, WebhookEvent
from services.queue.jobs import JOBS, RETRY, WORKING, Job
from services.worker.worker import PermanentError, Worker

OPENED = {"action": "opened", "repository": {"id": 1}, "issue": {"number": 7}}


@pytest.fixture
def now():
    return [1000.0]


@pytest.fixture
def calls():
    return []


@pytest.fixture
def worker(queue, session_factory, now, calls):
    return Worker(queue, session_factory, handler=lambda event: calls.append(event.id), backoff=(30, 120), clock=lambda: now[0])


def make_event(session, delivery="d-1", event_type="issues", payload=None, status="queued"):
    event = WebhookEvent(
        delivery_id=delivery,
        event_type=event_type,
        payload=OPENED if payload is None else payload,
        status=status,
    )
    session.add(event)
    session.commit()
    return event.id


def status_of(session, event_id):
    session.expire_all()
    return session.get(WebhookEvent, event_id).status


def failed_rows(session):
    return session.scalars(select(FailedJob)).all()


def test_a_new_issue_is_processed(worker, queue, session, calls):
    event_id = make_event(session)
    queue.push(Job(event_id))
    assert worker.run_once(1) is True
    assert status_of(session, event_id) == "processed"
    assert calls == [event_id]
    assert queue.client.llen(WORKING) == 0


def test_an_empty_queue_does_nothing(worker):
    assert worker.run_once(1) is False


def test_an_event_that_is_not_a_new_issue_is_skipped(worker, queue, session, calls):
    event_id = make_event(session, payload={**OPENED, "action": "edited"})
    queue.push(Job(event_id))
    worker.run_once(1)
    assert status_of(session, event_id) == "skipped"
    assert calls == []
    assert queue.client.llen(WORKING) == 0


def test_an_event_of_another_type_is_skipped(worker, queue, session, calls):
    event_id = make_event(session, event_type="push", payload={"ref": "refs/heads/main"})
    queue.push(Job(event_id))
    worker.run_once(1)
    assert status_of(session, event_id) == "skipped"
    assert calls == []


def test_a_job_for_a_finished_row_does_nothing(worker, queue, session, calls):
    event_id = make_event(session, status="processed")
    queue.push(Job(event_id))
    worker.run_once(1)
    assert calls == []
    assert queue.client.llen(WORKING) == 0


def test_a_job_for_a_missing_row_is_dropped(worker, queue, calls):
    queue.push(Job(999999))
    worker.run_once(1)
    assert calls == []
    assert queue.client.llen(WORKING) == 0


def test_an_unreadable_job_is_dropped(worker, queue):
    queue.client.lpush(JOBS, "not json")
    assert worker.run_once(1) is True
    assert queue.client.llen(WORKING) == 0


def test_a_second_event_for_the_same_issue_is_skipped(worker, queue, session, calls):
    first = make_event(session, "d-1")
    second = make_event(session, "d-2")
    queue.push(Job(first))
    queue.push(Job(second))
    worker.run_once(1)
    worker.run_once(1)
    assert status_of(session, first) == "processed"
    assert status_of(session, second) == "skipped"
    assert len(calls) == 1


def test_a_temporary_error_is_scheduled_for_retry_and_clears_the_marker(queue, session_factory, session, now):
    def boom(event):
        raise RuntimeError("down")

    worker = Worker(queue, session_factory, handler=boom, backoff=(30, 120), clock=lambda: now[0])
    event_id = make_event(session)
    queue.push(Job(event_id))
    worker.run_once(1)
    assert status_of(session, event_id) == "queued"
    assert queue.client.zscore(RETRY, Job(event_id, 2).encode()) == 1030.0
    assert queue.client.llen(WORKING) == 0
    assert queue.mark_seen(1, 7, "opened", 60) is True


def test_a_due_retry_runs_again_and_can_succeed(queue, session_factory, session, now):
    attempts = []

    def flaky(event):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("down")

    worker = Worker(queue, session_factory, handler=flaky, backoff=(30, 120), clock=lambda: now[0])
    event_id = make_event(session)
    queue.push(Job(event_id))
    worker.run_once(1)
    assert worker.run_once(1) is False
    now[0] = 1031.0
    assert worker.run_once(1) is True
    assert status_of(session, event_id) == "processed"
    assert len(attempts) == 2


def test_the_last_failed_attempt_is_recorded_as_failed(queue, session_factory, session, now):
    def boom(event):
        raise RuntimeError("still down")

    worker = Worker(queue, session_factory, handler=boom, backoff=(0, 0), clock=lambda: now[0])
    event_id = make_event(session)
    queue.push(Job(event_id))
    for _ in range(3):
        worker.run_once(1)
    assert status_of(session, event_id) == "failed"
    rows = failed_rows(session)
    assert len(rows) == 1
    assert rows[0].args == {"event_id": event_id, "attempt": 3}
    assert rows[0].delivery_id == "d-1"
    assert rows[0].error.startswith("RuntimeError")
    assert queue.client.llen(WORKING) == 0
    assert queue.client.zcard(RETRY) == 0


def test_a_permanent_error_skips_the_retries(queue, session_factory, session, now):
    def bad(event):
        raise PermanentError("cannot work")

    worker = Worker(queue, session_factory, handler=bad, clock=lambda: now[0])
    event_id = make_event(session)
    queue.push(Job(event_id))
    worker.run_once(1)
    assert status_of(session, event_id) == "failed"
    assert failed_rows(session)[0].args["attempt"] == 1
    assert queue.client.zcard(RETRY) == 0


def test_an_opened_event_without_an_issue_number_fails_for_good(worker, queue, session, calls):
    event_id = make_event(session, payload={"action": "opened", "repository": {"id": 1}})
    queue.push(Job(event_id))
    worker.run_once(1)
    assert status_of(session, event_id) == "failed"
    assert calls == []
    assert queue.client.zcard(RETRY) == 0


def test_start_puts_claimed_jobs_back_on_the_queue(worker, queue, session):
    event_id = make_event(session)
    queue.push(Job(event_id))
    queue.claim(1)
    worker.start()
    assert queue.client.llen(WORKING) == 0
    assert queue.client.llen(JOBS) == 1


def test_sweep_enqueues_a_received_row_that_was_never_pushed(worker, queue, session):
    event_id = make_event(session, status="received")
    session.execute(
        update(WebhookEvent)
        .where(WebhookEvent.id == event_id)
        .values(received_at=datetime.now(timezone.utc) - timedelta(seconds=300))
    )
    session.commit()
    assert worker.sweep() == 1
    assert queue.client.llen(JOBS) == 1
