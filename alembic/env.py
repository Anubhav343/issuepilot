"""Alembic environment: runs migrations online or as offline SQL against the URL from DATABASE_URL.
Imports the models module so autogenerate sees every table; uses the app's own engine factory.
"""

from logging.config import fileConfig

from alembic import context

from services.common.config import database_url
from services.common.db.base import Base
from services.common.db.mk_eng_session import make_engine
from services.common.db import models  # noqa: F401  # a model file not imported here makes autogenerate propose dropping its table

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)  # keeps pytest's loggers working when Alembic runs in the suite

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the SQL of the migrations as text instead of running it (alembic upgrade head --sql)."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and run the migrations (the normal mode)."""
    connectable = make_engine()

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():  # Postgres DDL is transactional: a migration applies fully or not at all
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
