"""Tests for the text helpers: newline normalising, declared type, template stripping and placeholders."""

from ml.data.text import clean_text, extract_declared_type, normalize_newlines


def test_windows_line_endings_are_normalized():
    assert normalize_newlines("a\r\nb\rc") == "a\nb\nc"


def test_declared_type_with_issue_prefix():
    body = "\r\nIssue Type: <b>Bug</b>\r\n\r\nSomething broke"
    assert extract_declared_type(body) == "bug"


def test_declared_type_without_prefix():
    body = "Type: <b>Feature Request</b>\r\n\r\nPlease add dark mode"
    assert extract_declared_type(body) == "feature request"


def test_no_declared_type_gives_none():
    assert extract_declared_type("I ran yo code and it failed") is None
    assert extract_declared_type(None) is None


def test_template_kept_by_default():
    text = clean_text("t", "Type: <b>Bug</b>\n\nApp crashes")
    assert text == "t type: <b>bug</b> app crashes"


def test_template_type_line_removed_when_stripping():
    text = clean_text("t", "Type: <b>Bug</b>\n\nApp crashes", strip_template=True)
    assert text == "t app crashes"


def test_html_comment_removed_when_stripping():
    body = "<!-- Do Not Delete This! feature_request_template -->\nPlease add dark mode"
    assert clean_text("t", body, strip_template=True) == "t please add dark mode"
    assert "do not delete" in clean_text("t", body)


def test_code_fence_becomes_placeholder():
    body = "Crash:\n```\nTraceback line\n```\nend"
    assert clean_text("t", body) == "t crash: codeblock end"


def test_url_becomes_placeholder():
    assert clean_text("t", "see https://example.com/a?b=1 now") == "t see url now"


def test_missing_body_is_ok():
    assert clean_text("Title", None) == "title"
