"""Shared fixtures: a migrated test database built through Alembic, and a per-test session that rolls back.
The test database name must end in _test; the public schema is dropped and rebuilt once per session.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from services.common.config import test_database_url
from services.common.db.mk_eng_session import make_engine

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
