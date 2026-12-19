"""FastAPI receiver for GitHub webhooks: raw request in, verified delivery stored once and queued, fast 2xx out.
Nothing is parsed or saved before the signature passes; a queue outage leaves the row received for the worker's sweep.
"""

import json
import logging
from collections.abc import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from services.common.config import redis_url, webhook_secret
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.queue.enqueue import enqueue_event
from services.queue.jobs import JobQueue
from services.webhook.signature import is_valid
from services.webhook.store import save_event

log = logging.getLogger(__name__)


def create_app(
    secret: str | None = None,
    session_factory: Callable[[], Session] | None = None,
    queue: JobQueue | None = None,
) -> FastAPI:
    secret = webhook_secret() if secret is None else secret
    if not secret:
        raise ValueError("the webhook secret must not be empty")
    session_factory = session_factory or make_session_factory(make_engine())
    queue = queue or JobQueue.from_url(redis_url())

    app = FastAPI(title="IssuePilot webhook receiver")

    def store(delivery_id: str, event_type: str, payload: dict) -> bool:
        with session_factory() as session:
            event_id = save_event(session, delivery_id, event_type, payload)
            if event_id is None:
                return False
            try:
                enqueue_event(session, queue, event_id)
            except RedisError:
                log.warning("queue unavailable; event %s stays received for the worker's sweep", event_id)
            return True

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}  # liveness only: no database or queue call, so a Redis outage cannot get a healthy receiver restarted

    def database_is_up() -> bool:
        try:
            with session_factory() as session:
                session.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False

    def queue_is_up() -> bool:
        try:
            return bool(queue.client.ping())
        except RedisError:
            return False

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        # readiness, unlike /healthz, may fail when a dependency is down: Kubernetes then stops sending traffic but does not restart the pod
        failed = []
        if not await run_in_threadpool(database_is_up):
            failed.append("database")
        if not await run_in_threadpool(queue_is_up):
            failed.append("queue")
        if failed:
            return JSONResponse({"status": "not ready", "failed": failed}, status_code=503)  # names only, never error text
        return JSONResponse({"status": "ready"})

    @app.post("/webhooks/github")
    async def receive(request: Request) -> JSONResponse:
        body = await request.body()
        if not is_valid(body, request.headers.get("x-hub-signature-256"), secret):
            raise HTTPException(status_code=401, detail="invalid signature")

        delivery_id = request.headers.get("x-github-delivery")
        event_type = request.headers.get("x-github-event")
        if not delivery_id or not event_type:
            raise HTTPException(status_code=400, detail="missing delivery or event header")

        try:
            payload = json.loads(body.replace(b"\\u0000", b""))  
        except ValueError:
            raise HTTPException(status_code=400, detail="body is not valid JSON")
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="body must be a JSON object")

        if event_type == "ping":
            return JSONResponse({"status": "pong"})

        is_new = await run_in_threadpool(store, delivery_id, event_type, payload)  # the database call is blocking, so keep it off the event loop
        if is_new:
            return JSONResponse({"status": "accepted"}, status_code=202)
        return JSONResponse({"status": "duplicate"})

    return app
