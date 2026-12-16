"""Shared fixtures: a migrated test database built through Alembic, rolled-back sessions, and an emptied test Redis.
The test database name must end in _test and the test Redis must not be database 0; both are wiped without asking.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from services.common.config import test_database_url, test_redis_url
from services.common.db.mk_eng_session import make_engine
from services.queue.jobs import JobQueue

ROOT = Path(__file__).resolve().parent.parent


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", (ROOT / "alembic").as_posix())
    return config


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    return alembic_config()


@pytest.fixture(scope="session")
def migrated_engine():
    try:
        url = test_database_url()
    except RuntimeError:
        pytest.skip("TEST_DATABASE_URL is not set")

    database = make_url(url).database or ""
    if not database.endswith("_test"):
        raise RuntimeError(
            f"Refusing to use {database!r}: the test database name must end in _test"
        )

    engine = make_engine(url)
    try:
        with engine.connect():
            pass
    except Exception as error:
        engine.dispose()
        pytest.skip(f"Test database is not reachable: {error.__class__.__name__}")

    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        command.upgrade(alembic_config(), "head")
        yield engine

    engine.dispose()


@pytest.fixture
def db_session(migrated_engine):
    connection = migrated_engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def connection(migrated_engine):
    conn = migrated_engine.connect()
    outer = conn.begin()
    yield conn
    outer.rollback()
    conn.close()


@pytest.fixture
def session(connection):
    with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
        yield s


@pytest.fixture
def session_factory(connection):
    def factory():
        return Session(bind=connection, join_transaction_mode="create_savepoint")

    return factory


@pytest.fixture(scope="session")
def redis_client():
    try:
        url = test_redis_url()
    except RuntimeError:
        pytest.skip("TEST_REDIS_URL is not set")

    client = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2)
    if client.connection_pool.connection_kwargs.get("db", 0) == 0:
        raise RuntimeError("Refusing to use Redis database 0 for tests: pick another number in TEST_REDIS_URL")
    try:
        client.ping()
    except RedisError as error:
        pytest.skip(f"Test Redis is not reachable: {error.__class__.__name__}")

    yield client
    client.close()


@pytest.fixture
def queue(redis_client):
    redis_client.flushdb()
    return JobQueue(redis_client)


def make_key_pair() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


@pytest.fixture(scope="session")
def app_key_pair() -> tuple[str, str]:
    return make_key_pair()


@pytest.fixture(scope="session")
def other_key_pair() -> tuple[str, str]:
    return make_key_pair()
