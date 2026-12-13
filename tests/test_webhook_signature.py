"""Tests for the webhook signature helper: valid, tampered, missing and malformed headers."""

from services.webhook.signature import is_valid, sign

SECRET = "test-secret"
BODY = b'{"action": "opened"}'


def test_a_signed_body_is_valid():
    assert is_valid(BODY, sign(BODY, SECRET), SECRET)


def test_an_edited_body_is_invalid():
    assert not is_valid(BODY + b" ", sign(BODY, SECRET), SECRET)


def test_a_wrong_secret_is_invalid():
    assert not is_valid(BODY, sign(BODY, "other-secret"), SECRET)


def test_missing_and_malformed_headers_are_invalid():
    assert not is_valid(BODY, None, SECRET)
    assert not is_valid(BODY, "", SECRET)
    assert not is_valid(BODY, sign(BODY, SECRET).removeprefix("sha256="), SECRET)
    assert not is_valid(BODY, "sha1=" + "0" * 40, SECRET)


def test_reserialised_json_changes_the_signature():
    spaced = b'{"action":"opened"}'
    assert not is_valid(spaced, sign(BODY, SECRET), SECRET)
