
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from services.common.config import database_url


def make_engine(url: str | None = None, echo: bool = False) -> Engine:
    # pool_pre_ping tests a pooled connection before using it, so a database
    # restart does not leave the worker holding dead connections.
    # echo=True prints every SQL statement, which is handy for learning.
    return create_engine(url or database_url(), echo=echo, pool_pre_ping=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    # Calling the factory gives a new Session. Use it in a `with` block so the
    # session is always closed.
    return sessionmaker(engine)
