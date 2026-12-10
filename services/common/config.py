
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
