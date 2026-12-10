from logging.config import fileConfig

from alembic import context

from services.common.config import database_url
from services.common.db.base import Base
from services.common.db.mk_eng_session import make_engine

# Importing the models module registers every table on Base.metadata. If a
# model file is not imported here, autogenerate cannot see its table and would
# propose dropping it.
from services.common.db import models  # noqa: F401

# The Alembic Config object gives access to the values in alembic.ini.
config = context.config

# Set up Python logging from the [loggers] sections of alembic.ini.
if config.config_file_name is not None:
    # disable_existing_loggers=False keeps other loggers (for example pytest's)
    # working when Alembic runs inside the test suite.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# The description of the schema that autogenerate compares with the database.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the SQL of the migrations as text instead of running it.

    Only a URL is needed, no connection. Used with: alembic upgrade head --sql
    """
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and run the migrations (the normal mode).

    The engine comes from the same code the app uses, and the URL comes from
    the DATABASE_URL environment variable (read from .env when present).
    """
    connectable = make_engine()

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        # Postgres can undo schema changes, so the whole migration runs in one
        # transaction: it fully applies or not at all.
        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
