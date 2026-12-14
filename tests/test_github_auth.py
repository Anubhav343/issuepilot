"""Tests the GitHub App JWT: claims, lifetime, signature and the handling of bad key files.
Uses throwaway RSA keys generated per test session, never the real key.
"""

import time

import jwt
import pytest

from services.github.auth import make_app_jwt, read_private_key

NOW = 1_800_000_000
NO_TIME_CHECKS = {"verify_exp": False, "verify_iat": False}


def decode(token, public_pem):
    return jwt.decode(token, public_pem, algorithms=["RS256"], options=NO_TIME_CHECKS)


def test_claims_carry_issuer_and_times(app_key_pair):
    private_pem, public_pem = app_key_pair
    claims = decode(make_app_jwt("client-abc", private_pem, now=NOW), public_pem)
    assert claims == {"iss": "client-abc", "iat": NOW - 60, "exp": NOW + 540}


def test_lifetime_stays_inside_githubs_ten_minute_cap(app_key_pair):
    private_pem, public_pem = app_key_pair
    claims = decode(make_app_jwt("client-abc", private_pem, now=NOW), public_pem)
    assert claims["exp"] - NOW <= 600


def test_algorithm_is_rs256(app_key_pair):
    token = make_app_jwt("client-abc", app_key_pair[0], now=NOW)
    assert jwt.get_unverified_header(token)["alg"] == "RS256"


def test_signature_fails_with_a_different_public_key(app_key_pair, other_key_pair):
    token = make_app_jwt("client-abc", app_key_pair[0], now=NOW)
    with pytest.raises(jwt.InvalidSignatureError):
        decode(token, other_key_pair[1])


def test_default_time_is_the_current_time(app_key_pair):
    private_pem, public_pem = app_key_pair
    claims = decode(make_app_jwt("client-abc", private_pem), public_pem)
    assert abs(claims["iat"] - (time.time() - 60)) < 5


def test_invalid_key_text_raises_without_echoing_it():
    with pytest.raises(RuntimeError) as error:
        make_app_jwt("client-abc", "SECRET-KEY-TEXT", now=NOW)
    assert "SECRET-KEY-TEXT" not in str(error.value)


def test_read_private_key_returns_the_file_text(tmp_path):
    key_file = tmp_path / "key.pem"
    key_file.write_text("key text", encoding="utf-8")
    assert read_private_key(key_file) == "key text"


def test_missing_key_file_gives_a_clear_error(tmp_path):
    missing = tmp_path / "missing.pem"
    with pytest.raises(RuntimeError, match="Cannot read the GitHub App private key"):
        read_private_key(missing)
