# 0007 Phase 4.4: queue and dedupe

Result: after a delivery is stored, the receiver pushes its id onto a Redis queue and marks the row `queued`. A worker claims jobs, runs a handler for new issues, and moves each row to `processed`, `skipped` or `failed`. Failed jobs are retried with a delay and, when attempts run out, recorded in `failed_jobs`. The handler only logs for now; the triage task comes in 4.6.

1. **Why not Celery.** The plan named Celery. A hand-written Redis queue and worker replaced it on 2026-12-13: it exposes the mechanics (claim, acknowledge, retry, dead-letter) that Celery hides, and it is enough for one worker on one machine. The cost is that scheduling, monitoring and multi-worker coordination are not available and would have to be built.

2. **Setup.** `redis==8.2.0` in `requirements.txt`. `REDIS_URL` and `TEST_REDIS_URL` are read through `redis_url()` and `test_redis_url()` in `services/common/config.py`. The test Redis must be database 15; the fixture refuses database 0 and flushes the test database before each test. Start the worker with `python -m services.worker.run`.

3. **Redis keys.**

   | Key | Type | Use |
   |---|---|---|
   | `issuepilot:jobs` | list | Waiting jobs. The producer pushes on the left, the worker takes from the right, so the order is first in, first out. |
   | `issuepilot:working` | list | Jobs a worker has claimed and not yet acknowledged. |
   | `issuepilot:retry` | sorted set | Jobs waiting for a retry; the score is the time they are due. |
   | `issuepilot:seen:<repo>:<issue>:<action>` | string | Marker with a one-hour expiry that says this issue event was already handled. |

   A job is the JSON text `{"event_id": ..., "attempt": ...}`. The queue stores only the event id; the payload stays in `webhook_events`.

4. **Claiming.** The worker uses `BLMOVE` to move a job from `jobs` to `working` in one step, instead of `BRPOP`, which would remove the job from Redis before the worker has finished it. A job is removed from `working` only after its result has been saved. If the worker stops in between, the job is still in `working`; at start-up the worker moves everything in `working` back to `jobs`.

5. **Delivery guarantee.** At least once. A job can run twice (for example after a crash between saving and acknowledging), so running it must be harmless. Before work starts, the worker reads the row; if the status is already `processed`, `skipped` or `failed`, the job is acknowledged and nothing else happens.

6. **Statuses.** `received` (stored) -> `queued` (pushed) -> `processed`, `skipped` or `failed`. Only `issues` events with action `opened` reach the handler. Every other event type or action is marked `skipped`.

7. **Three dedupe layers.** The delivery id (4.3) stops the same delivery being stored twice. The status check in point 5 stops the same stored event being processed twice. The issue marker stops two different deliveries about the same issue and action being processed twice. The marker is set with `SET NX` and an expiry before the handler runs, and cleared if the job fails, so a retry is not mistaken for a repeat.

8. **Retries.** Up to 3 attempts, with delays of 30 and 120 seconds before attempts 2 and 3. A failed attempt is moved from `working` to `retry` in one transaction. Each pass of the worker moves due jobs from `retry` back to `jobs`. A `PermanentError` (for example a payload missing the repository or issue number) skips the retries. When attempts run out or the error is permanent, a row is added to `failed_jobs` (task name, `{"event_id", "attempt"}`, error text, and `delivery_id`, which links back to the event) and the event is marked `failed`. The delivery id link is what lets a dashboard retry a failed job later without copying the payload.

9. **Redis down.** The receiver saves the event first and then tries to enqueue. If Redis is unreachable, it logs a warning and still answers 202; the row stays `received`. About once a minute the worker finds `received` rows older than 60 seconds and enqueues them, and at start-up it also re-pushes `queued` rows older than 600 seconds whose job may have been lost with Redis. The database row, not the queue, is the record of what has to be done.

10. **Tests.** 36 new tests (266 to 302) cover the queue, enqueueing and the sweep, the worker (processing, skipping, markers, retries, permanent errors, restart recovery) and the receiver (queued after a new delivery, queued once for a repeated delivery, not queued when rejected, ping not queued, event kept as `received` when Redis is down). One 4.3 test now expects `queued`. Full suite: 302 passed, 0 skipped. Manual check with a throwaway secret: with no worker, a new event was `queued` and the list held one job; after the worker started it was `processed`; a `closed` event was `skipped`; a second `opened` for the same issue with a new delivery id was `skipped`; with Redis stopped the request returned 202 and the row stayed `received`, and after Redis came back the sweep processed it.

11. **Limitations.** One worker only; two workers would need a claim that identifies its owner, and the start-up recovery would then move another worker's jobs. The timings (3 attempts, 30 and 120 seconds, one-hour marker, 60 and 600 second sweep ages) are placeholders and have not been tested under load. The sweep age is measured from `received_at`, so a row older than 60 seconds is picked up at the next sweep after Redis returns. There is no dashboard view of `failed_jobs` yet. The handler does not do triage yet, so `processed` only means the handler returned.
