"""Extracts the original issue a maintainer names in a duplicate issue's comments, from regex forms of "dup of #N".
Bots are ignored, links to other repos are skipped, and the last statement wins; all named numbers are kept.
"""

import re
from dataclasses import dataclass

REPO = "microsoft/vscode"

_REFERENCE = (
    r"(?:https?://(?:www\.)?github\.com/(?P<repo>[\w.-]+/[\w.-]+)/issues/(?P<url_number>\d+)"
    r"|#(?P<hash_number>\d+))"
)

_WORD_FORM = re.compile(
    r"^[ \t]*dup(?:e|licate)?s?\b[ \t]*(?:of\b)?[ \t]*:?[ \t]*"
    r"(?:(?:the|pinned|existing)[ \t]+)*(?:issue[ \t]+)?"
    + _REFERENCE,
    re.IGNORECASE | re.MULTILINE,
)

_COMMAND_FORM = re.compile(
    r"^[ \t]*[/\\]duplicate\b[^\n]{0,200}?" + _REFERENCE,
    re.IGNORECASE | re.MULTILINE,
)

_CLOSING_FORM = re.compile(
    r"closing[ \t]+as[ \t]+(?:a[ \t]+)?duplicate[ \t]+of[ \t]*:?[ \t]*" + _REFERENCE,
    re.IGNORECASE,
)

_PATTERNS = (_WORD_FORM, _COMMAND_FORM, _CLOSING_FORM)

_KNOWN_BOT_LOGINS = {"vscodenpa", "vscode-triage-bot"}


@dataclass(frozen=True)
class Original:
    number: int
    author: str
    all_numbers: tuple


def _is_bot(comment: dict) -> bool:
    user = comment.get("user") or {}
    login = user.get("login") or ""
    return (
        user.get("type") == "Bot"
        or login.endswith("[bot]")
        or login.lower() in _KNOWN_BOT_LOGINS
    )


def extract_original(issue_number: int, comments: list) -> "Original | None":
    found = []
    for comment in comments:
        if _is_bot(comment):
            continue
        author = (comment.get("user") or {}).get("login", "")
        body = comment.get("body") or ""
        in_comment = []
        for pattern in _PATTERNS:
            for match in pattern.finditer(body):
                repo = match.group("repo")
                if repo is not None and repo.lower() != REPO:
                    continue
                number = int(match.group("url_number") or match.group("hash_number"))
                if number == issue_number:
                    continue
                in_comment.append((match.start(), number))
        for _, number in sorted(in_comment):  # position order inside one comment, so "last" means last written
            found.append((number, author))

    if not found:
        return None
    all_numbers = tuple(dict.fromkeys(number for number, _ in found))
    last_number, last_author = found[-1]
    return Original(last_number, last_author, all_numbers)
