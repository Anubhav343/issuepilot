"""Tests for the false-flag report helpers: title normalising, test-item detection, describe and summarize."""

from ml.retrieval.false_flags import describe, looks_like_test_item, normalize_title, summarize


def pool_row(number, title, body="b", created="2020-01-01T00:00:00Z"):
    return {"number": number, "title": title, "body": body, "created_at": created}


def test_titles_are_compared_ignoring_case_and_spacing():
    assert normalize_title("  Crash   In Terminal ") == "crash in terminal"
    assert normalize_title(None) == ""


def test_test_item_titles():
    assert looks_like_test_item("Testing #12345")
    assert looks_like_test_item("  testing #1")
    assert not looks_like_test_item("Unit testing #1 idea")


def test_describe_and_summarize():
    pool_rows = [pool_row(10, "Same title"), pool_row(20, "same  TITLE"), pool_row(30, "Testing #9", body="  ")]
    row_of = {10: 0, 20: 1, 30: 2}
    first = describe(pool_rows, 1, 10, row_of, 0.99)
    second = describe(pool_rows, 2, 10, row_of, 0.97)
    assert first["match"] == 10 and first["query"] == 20
    assert second["query_body_empty"] is True
    text = summarize([first, second])
    assert "2 flags" in text
    assert "same title as the match: 1 (50%)" in text
    assert "'Testing #' title: 1 (50%)" in text
    assert "empty body: 1 (50%)" in text


def test_summarize_with_no_rows():
    assert summarize([]) == "none"
