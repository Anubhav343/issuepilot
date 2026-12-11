"""Tests for require_env and the database URL helpers."""

import pytest

from services.common import config


def test_require_env_returns_the_value(monkeypatch):
    monkeypatch.setenv("ISSUEPILOT_TEST_VALUE", "abc")
    assert config.require_env("ISSUEPILOT_TEST_VALUE") == "abc"


def test_require_env_raises_when_missing(monkeypatch):
    monkeypatch.delenv("ISSUEPILOT_TEST_VALUE", raising=False)
    with pytest.raises(RuntimeError, match="ISSUEPILOT_TEST_VALUE"):
        config.require_env("ISSUEPILOT_TEST_VALUE")


def test_require_env_raises_when_empty(monkeypatch):
    monkeypatch.setenv("ISSUEPILOT_TEST_VALUE", "")
    with pytest.raises(RuntimeError):
        config.require_env("ISSUEPILOT_TEST_VALUE")


def test_database_urls_read_their_own_variables(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/dev")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://u:p@h/test")
    assert config.database_url().endswith("/dev")
    assert config.test_database_url().endswith("/test")
