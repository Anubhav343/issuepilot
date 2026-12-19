"""Tests for the receiver's readiness route: 200 only when the database and the queue both answer, 503 naming what failed."""

from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

from services.webhook.app import create_app


class FakeSession:
    def __init__(self, error=None):
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def execute(self, statement):
        if self.error:
            raise self.error


class FakeRedis:
    def __init__(self, error=None):
        self.error = error

    def ping(self):
        if self.error:
            raise self.error
        return True


class FakeQueue:
    def __init__(self, error=None):
        self.client = FakeRedis(error)


def make_client(database_error=None, queue_error=None):
    app = create_app(
        secret="test-secret",
        session_factory=lambda: FakeSession(database_error),
        queue=FakeQueue(queue_error),
    )
    return TestClient(app)


DATABASE_DOWN = OperationalError("SELECT 1", {}, Exception("connection refused"))
QUEUE_DOWN = RedisConnectionError("connection refused")


def test_readyz_is_ready_when_both_dependencies_answer():
    response = make_client().get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_fails_when_the_database_is_down():
    response = make_client(database_error=DATABASE_DOWN).get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready", "failed": ["database"]}


def test_readyz_fails_when_the_queue_is_down():
    response = make_client(queue_error=QUEUE_DOWN).get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready", "failed": ["queue"]}


def test_readyz_names_both_when_both_are_down():
    response = make_client(DATABASE_DOWN, QUEUE_DOWN).get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not ready", "failed": ["database", "queue"]}


def test_readyz_does_not_leak_error_text():
    response = make_client(database_error=DATABASE_DOWN).get("/readyz")
    assert "refused" not in response.text


def test_readyz_is_ready_against_the_real_test_services(session_factory, queue):
    client = TestClient(create_app(secret="test-secret", session_factory=session_factory, queue=queue))
    assert client.get("/readyz").status_code == 200
