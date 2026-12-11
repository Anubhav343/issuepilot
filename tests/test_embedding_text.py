"""Tests for embedding_text: case, title order, code blocks, URLs and optional template stripping."""

from ml.data.text import clean_text, embedding_text

REPORTER_BODY = (
    "<!-- Do Not Delete This! bug_report_template -->\n"
    "Type: <b>Bug</b>\n\n"
    "App crashes\n\n"
    "VS Code version: Code 1.0\n"
    "<details>\n<summary>System Info</summary>\n\n|Item|Value|\n|---|---|\n|CPUs|i5|\n</details>\n"
)


def test_case_is_kept():
    assert embedding_text("Crash In Terminal", "Body") == "Crash In Terminal Body"


def test_title_comes_first_even_with_a_very_long_body():
    text = embedding_text("My Title", "word " * 5000)
    assert text.startswith("My Title word")


def test_code_block_content_is_kept():
    text = embedding_text("t", "Crash:\n```\nTraceback line\n```\nend")
    assert "Traceback line" in text
    assert "codeblock" not in text


def test_clean_text_would_have_dropped_that_code():
    assert "traceback" not in clean_text("t", "Crash:\n```\nTraceback line\n```\nend")


def test_url_becomes_placeholder():
    assert embedding_text("t", "see https://example.com/a?b=1 now") == "t see url now"


def test_template_is_kept_by_default():
    text = embedding_text("t", "Type: <b>Bug</b>\n\nApp crashes")
    assert text == "t Type: <b>Bug</b> App crashes"


def test_strip_template_removes_comment_type_line_and_system_info():
    text = embedding_text("t", REPORTER_BODY, strip_template=True)
    assert text == "t App crashes VS Code version: Code 1.0"


def test_system_info_stays_when_not_stripping():
    assert "System Info" in embedding_text("t", REPORTER_BODY)


def test_missing_body_and_windows_line_endings():
    assert embedding_text("Title", None) == "Title"
    assert embedding_text("a", "b\r\nc") == "a b c"
