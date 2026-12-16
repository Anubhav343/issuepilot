"""Queue worker: claims a job, loads its webhook_events row, and records processed, skipped, a retry or failed.
The result is committed before the job is acked, so a crash reruns the job and the final-status check makes the rerun a no-op.
"""

import logging
import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from services.common.db.models import FailedJob, WebhookEvent
from services.queue.enqueue import requeue_stale
from services.queue.jobs import Job, JobQueue

log = logging.getLogger(__name__)

FINAL_STATUSES = {"processed", "skipped", "failed"}
TASK_NAME = "triage_event"
STALE_RECEIVED_SECONDS = 60
STALE_QUEUED_SECONDS = 600


class PermanentError(Exception):
    """An error a retry cannot fix, so the job goes straight to failed."""


def log_handler(event: WebhookEvent) -> None:
    log.info("handled event %s (delivery %s)", event.id, event.delivery_id)


def is_new_issue(event: WebhookEvent) -> bool:
    return event.event_type == "issues" and event.payload.get("action") == "opened"


def marker_of(event: WebhookEvent) -> tuple[int, int, str]:
    try:
        payload = event.payload
        return payload["repository"]["id"], payload["issue"]["number"], payload["action"]
    except (KeyError, TypeError) as error:
        raise PermanentError("payload lacks the repository id or the issue number") from error


class Worker:
    def __init__(
        self,
        queue: JobQueue,
        session_factory: Callable[[], Session],
        handler: Callable[[WebhookEvent], None] = log_handler,
        max_attempts: int = 3,
        backoff: tuple[float, ...] = (30, 120),
        seen_ttl: int = 3600,
        clock: Callable[[], float] = time.time,
    ):
        self.queue = queue
        self.session_factory = session_factory
        self.handler = handler
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.seen_ttl = seen_ttl
        self.clock = clock

    def start(self) -> None:
        recovered = self.queue.recover_working()
        with self.session_factory() as session:
            stale = requeue_stale(session, self.queue, "received", STALE_RECEIVED_SECONDS)
            stale += requeue_stale(session, self.queue, "queued", STALE_QUEUED_SECONDS)  # only at start: in the loop a long backlog would be re-pushed every minute
        log.info("worker started; recovered %s claimed jobs, re-enqueued %s stale rows", recovered, stale)

    def sweep(self) -> int:
        with self.session_factory() as session:
            return requeue_stale(session, self.queue, "received", STALE_RECEIVED_SECONDS)

    def run_once(self, block_seconds: int = 5) -> bool:
        self.queue.release_due(self.clock())
        raw = self.queue.claim(block_seconds)
        if raw is None:
            return False
        try:
            job = Job.decode(raw)
        except (ValueError, KeyError, TypeError):
            log.error("dropping unreadable job %r", raw)
            self.queue.ack(raw)
            return True
        self.run_job(raw, job)
        return True

    def run_forever(self, should_stop: Callable[[], bool], sweep_every: float = 60.0) -> None:
        last_sweep = self.clock()
        while not should_stop():
            try:
                if self.clock() - last_sweep >= sweep_every:
                    self.sweep()
                    last_sweep = self.clock()
                self.run_once()
            except Exception:
                log.exception("worker pass failed; pausing before the next pass")
                time.sleep(5)

    def run_job(self, raw: str, job: Job) -> None:
        with self.session_factory() as session:
            event = session.get(WebhookEvent, job.event_id)
            if event is None:
                log.error("job for missing event %s dropped", job.event_id)
                self.queue.ack(raw)
                return
            if event.status in FINAL_STATUSES:
                self.queue.ack(raw)
                return

            key = None
            owned = False
            try:
                if is_new_issue(event):
                    key = marker_of(event)
                    owned = self.queue.mark_seen(*key, self.seen_ttl)
                    if owned:
                        self.handler(event)
                    outcome = "processed" if owned else "skipped"
                else:
                    outcome = "skipped"
                event.status = outcome
                session.commit()
            except Exception as error:
                session.rollback()
                if owned and key is not None:
                    self.queue.clear_seen(*key) 
                self.handle_error(session, event, job, raw, error)
                return
            self.queue.ack(raw)

    def handle_error(self, session: Session, event: WebhookEvent, job: Job, raw: str, error: Exception) -> None:
        if not isinstance(error, PermanentError) and job.attempt < self.max_attempts:
            delay = self.backoff[min(job.attempt - 1, len(self.backoff) - 1)]
            self.queue.schedule_retry(raw, Job(job.event_id, job.attempt + 1), self.clock() + delay)
            log.warning("event %s failed on attempt %s, retrying in %ss: %s", job.event_id, job.attempt, delay, error)
            return
        session.add(
            FailedJob(
                task_name=TASK_NAME,
                args={"event_id": job.event_id, "attempt": job.attempt},
                error=f"{type(error).__name__}: {error}"[:2000],
                delivery_id=event.delivery_id,
            )
        )
        event.status = "failed"
        session.commit()
        self.queue.ack(raw)
        log.error("event %s failed for good after %s attempts: %s", job.event_id, job.attempt, error)
