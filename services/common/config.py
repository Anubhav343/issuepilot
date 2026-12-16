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


def github_app_client_id() -> str:
    return require_env("GITHUB_APP_CLIENT_ID")


def github_app_private_key_path() -> str:
    return require_env("GITHUB_APP_PRIVATE_KEY_PATH")


def mlflow_tracking_uri() -> str:
    return require_env("MLFLOW_TRACKING_URI")


def redis_url() -> str:
    return require_env("REDIS_URL")


def test_redis_url() -> str:
    return require_env("TEST_REDIS_URL")
