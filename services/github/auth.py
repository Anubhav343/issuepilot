"""Builds the short-lived RS256 JWT that identifies the GitHub App to GitHub.
The private key text is never logged and never appears in an error message.
"""

import time
from pathlib import Path

import jwt

JWT_BACKDATE_SECONDS = 60  # tolerates a local clock that runs slightly ahead of GitHub's
JWT_LIFETIME_SECONDS = 540  # GitHub's cap is 10 minutes; this leaves room for clock skew


def read_private_key(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(f"Cannot read the GitHub App private key at {path}") from error


def make_app_jwt(client_id: str, private_key: str, now: float | None = None) -> str:
    issued = int(time.time() if now is None else now)
    claims = {
        "iss": client_id,
        "iat": issued - JWT_BACKDATE_SECONDS,
        "exp": issued + JWT_LIFETIME_SECONDS,
    }
    try:
        return jwt.encode(claims, private_key, algorithm="RS256")
    except (ValueError, jwt.PyJWTError):
        raise RuntimeError("The GitHub App private key is not a valid RSA key") from None  # from None: the original error could echo key text
