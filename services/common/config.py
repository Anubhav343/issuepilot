"""Reads service settings from the environment, loading .env first for local runs.
A missing variable fails loudly at first use instead of falling back to a default.
"""

import os

from dotenv import load_dotenv

load_dotenv()


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Environment variable {name} is not set. "
        )
    return value


def database_url() -> str:
    return require_env("DATABASE_URL")


def test_database_url() -> str:
    return require_env("TEST_DATABASE_URL")


def webhook_secret() -> str:
    return require_env("GITHUB_WEBHOOK_SECRET")


def redis_url() -> str:
    return require_env("REDIS_URL")


def test_redis_url() -> str:
    return require_env("TEST_REDIS_URL")
