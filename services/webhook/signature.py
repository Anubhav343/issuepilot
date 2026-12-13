"""Checks GitHub's X-Hub-Signature-256 header against the raw request body and the shared secret.
The caller must pass the exact bytes received; re-serialised JSON produces a different digest.
"""

import hashlib
import hmac

PREFIX = "sha256="


def sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return PREFIX + digest


def is_valid(body: bytes, header: str | None, secret: str) -> bool:
    if not header or not header.startswith(PREFIX):
        return False
    return hmac.compare_digest(sign(body, secret), header)  # constant time, so timing leaks nothing about the match
