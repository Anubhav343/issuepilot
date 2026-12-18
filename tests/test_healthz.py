"""Test for the receiver's liveness route: it answers 200 without touching the database or the queue."""

from fastapi.testclient import TestClient

from services.webhook.app import create_app


def test_healthz_answers_without_the_database_or_the_queue():
    def no_session():
        raise AssertionError("the database must not be touched")

    client = TestClient(create_app(secret="test-secret", session_factory=no_session, queue=object()))
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
