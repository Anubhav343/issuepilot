"""Builds the SQLAlchemy engine and session factory from DATABASE_URL, or from a URL passed in.
pool_pre_ping drops dead pooled connections before use, so a restarted database does not surface as a failed request.
"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from services.common.config import database_url


def make_engine(url: str | None = None, echo: bool = False) -> Engine:
    return create_engine(url or database_url(), echo=echo, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine)
