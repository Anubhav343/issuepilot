"""Rule-based vetoes that turn a duplicate flag into a non-flag: uninformative issues and mismatched error signatures.
A vetoed score becomes -1.0, so it falls below any threshold; the rules read only the two issues' own text.
"""

import re
from collections import Counter

import numpy as np

from ml.data.text import embedding_text

MIN_BODY_WORDS = 3
MIN_TITLE_WORDS = 5

_TEMPLATE_PHRASES = re.compile(
    r"add issue description here"
    r"|does this issue occur when all extensions are disabled\?:?"
    r"|(?:copilot chat )?extension version:?"
    r"|(?:vs ?code|visual studio code) version:?"
    r"|(?:remote )?os version:?"
    r"|steps to reproduce:?"
    r"|expected (?:behaviou?r|result):?"
    r"|actual (?:behaviou?r|result):?"
    r"|feature \(e\.g\. [^)]*\):?"
    r"|selected model \(e\.g\. [^)]*\):?"
    r"|\blogs:?|\bmodes:?|\bextensions:?|yes/no|\bnone\b",
    re.IGNORECASE,
)
_VERSION_BLOCK = re.compile(r"code(?: - insiders)?\s+[\d.]+(?:-insider)?(?:\s+\([^)]*\))+", re.IGNORECASE)
_SYSTEM_WORDS = re.compile(r"\b(?:windows_nt|darwin|linux|x64|arm64|ia32|snap)\b", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]{2,}")
_TITLE_WORD = re.compile(r"\w+")

_LISTENER_CODE = re.compile(r"^\s*\[([0-9a-f]{2,4})\]\s*potential listener leak", re.IGNORECASE)
_PROPERTY = re.compile(r"\((reading|setting) '([^']+)'\)", re.IGNORECASE)


def body_words(body):
    text = embedding_text("", body, strip_template=True)
    text = _VERSION_BLOCK.sub(" ", text)
    text = _TEMPLATE_PHRASES.sub(" ", text)
    text = _SYSTEM_WORDS.sub(" ", text)
    return len(_WORD.findall(text))


def is_uninformative(row):
    return body_words(row["body"]) < MIN_BODY_WORDS and len(_TITLE_WORD.findall(row["title"] or "")) < MIN_TITLE_WORDS


def signature(title):
    title = title or ""
    match = _LISTENER_CODE.match(title)
    if match:
        return ("listener", match.group(1).lower())
    match = _PROPERTY.search(title)
    if match:
        return ("property", match.group(2))
    return None


def veto_reason(query_row, match_row):
    if is_uninformative(query_row) or is_uninformative(match_row):
        return "uninformative"
    a, b = signature(query_row["title"]), signature(match_row["title"])
    if a and b and a[0] == b[0] and a[1] != b[1]:
        return "signature"
    return None


def veto_reasons(pool_rows, row_of, rows, found_numbers):
    reasons = []
    for row, number in zip(rows, found_numbers):
        if number < 0:
            reasons.append(None)
        else:
            reasons.append(veto_reason(pool_rows[row], pool_rows[row_of[int(number)]]))
    return reasons


def apply_vetoes(scores, reasons):
    vetoed = np.array([r is not None for r in reasons], dtype=bool)
    return np.where(vetoed, -1.0, np.asarray(scores, dtype=np.float64))


def count_vetoes(scores, reasons, min_score):
    return Counter(r for s, r in zip(scores, reasons) if r is not None and s >= min_score)
