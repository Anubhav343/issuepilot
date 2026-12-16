"""Tests for the duplicate-flag guards: word counting, uninformative issues, signatures and vetoes."""

import numpy as np

from ml.retrieval.guards import (
    apply_vetoes,
    body_words,
    count_vetoes,
    is_uninformative,
    signature,
    veto_reason,
    veto_reasons,
)

FORM = "Does this issue occur when all extensions are disabled?: Yes/No - VS Code Version: - OS Version: Steps to Reproduce: 1. 2."
COPILOT_FORM = (
    "- Copilot Chat Extension Version: - VS Code Version: - OS Version: - Feature (e.g. agent/edit/ask mode): "
    "- Selected model (e.g. GPT 4.1, Claude 3.7 Sonnet): - Logs: Steps to Reproduce: 1. 2."
)
AUTO_INFO = "VS Code version: Code 1.90.2 (5437499feb04f7a586f677b155b039bc2b3669eb, 2024-06-18T22:34:26.404Z) OS version: Windows_NT x64 10.0.22631 Modes:"


def row(title, body):
    return {"title": title, "body": body}


def test_empty_form_has_no_words():
    assert body_words(FORM) == 0
    assert body_words(COPILOT_FORM) == 0
    assert body_words(AUTO_INFO) == 0
    assert body_words("") == 0


def test_real_text_survives_the_form():
    assert body_words("Slows down in performance " + AUTO_INFO) >= 3
    assert body_words("Steps to Reproduce: 1. Open a file 2. Press save and it crashes") >= 5


def test_non_english_text_counts_as_content():
    assert body_words("в нижнем где стоит live server ничего и кнопка пропала " + AUTO_INFO) >= 5


def test_uninformative_needs_empty_body_and_short_title():
    assert is_uninformative(row("Bug report", FORM))
    assert is_uninformative(row("issue 2", COPILOT_FORM))
    assert is_uninformative(row("fcfdfcf", "fcfdfcf " + AUTO_INFO))
    assert not is_uninformative(row("Link parsing stoped where comments include a single quote", FORM))
    assert not is_uninformative(row("slows down", "Vs Code Slows down in performance " + AUTO_INFO))


def test_listener_leak_signature_is_the_bracket_code():
    assert signature("[13e] potential listener LEAK detected, having 717 listeners already.") == ("listener", "13e")
    assert signature("[915] potential listener LEAK detected") == ("listener", "915")
    assert signature("[PROPOSAL] Suggest Widget: Make Text Inherit Icon Colour") is None
    assert signature("[2024] Feature request") is None


def test_property_signature():
    assert signature("Cannot read properties of null (reading 'modelInfo')") == ("property", "modelInfo")
    assert signature("Cannot set properties of undefined (setting 'terminal')") == ("property", "terminal")
    assert signature("Crash on save") is None


def test_veto_reasons():
    leak_a = row("[13e] potential listener LEAK detected", "```javascript Error at create in event.ts " * 3)
    leak_b = row("[915] potential listener LEAK detected", "```javascript Error at create in event.ts " * 3)
    leak_c = row("[13e] potential listener LEAK detected, having 5", "```javascript Error at create in event.ts " * 3)
    assert veto_reason(leak_a, leak_b) == "signature"
    assert veto_reason(leak_a, leak_c) is None
    assert veto_reason(row("Bug report", FORM), row("Bug report", FORM)) == "uninformative"
    real = row("Cannot read properties of null (reading 'a')", "Error at line one in file two three four")
    other = row("Cannot read properties of null (reading 'b')", "Error at line one in file two three four")
    assert veto_reason(real, other) == "signature"
    assert veto_reason(real, row("Totally different", "Several real words describing the problem here")) is None


def test_veto_reasons_skip_missing_matches():
    rows = [row("Bug report", FORM), row("Bug report", FORM)]
    row_of = {1: 0, 2: 1}
    assert veto_reasons(rows, row_of, [0, 1], np.array([-1, 2])) == [None, "uninformative"]


def test_apply_and_count():
    scores = np.array([0.99, 0.97, 0.5])
    reasons = ["signature", None, "uninformative"]
    assert apply_vetoes(scores, reasons).tolist() == [-1.0, 0.97, -1.0]
    assert dict(count_vetoes(scores, reasons, 0.90)) == {"signature": 1}
