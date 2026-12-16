"""Tests for merge_pool and check_cutoff: merging labeled and duplicate issues into one sorted pool."""

import pytest

from ml.retrieval.build_pool import CUTOFF, check_cutoff, merge_pool


def labeled(number, created="2020-01-01T00:00:00Z", title="t", body="b"):
    return {
        "number": number,
        "title": title,
        "body": body,
        "label": "bug",
        "source_labels": "bug",
        "state": "closed",
        "created_at": created,
        "closed_at": None,
    }


def item(number, created="2020-01-01T00:00:00Z", title="t", body="b", pr=False):
    issue = {
        "number": number,
        "title": title,
        "body": body,
        "state": "closed",
        "created_at": created,
        "labels": [{"name": "*duplicate"}],
    }
    if pr:
        issue["pull_request"] = {}
    return issue


def by_number(rows):
    return {r["number"]: r for r in rows}


def test_labeled_only_issue_is_not_flagged_as_duplicate():
    rows, _ = merge_pool([labeled(1)], [])
    assert rows[0]["in_labeled"] is True
    assert rows[0]["is_duplicate"] is False


def test_issue_only_in_duplicate_pull_is_added():
    rows, stats = merge_pool([labeled(1)], [item(2)])
    row = by_number(rows)[2]
    assert row["in_labeled"] is False
    assert row["is_duplicate"] is True
    assert stats["only_duplicate"] == 1


def test_issue_in_both_appears_once_and_is_flagged():
    rows, stats = merge_pool([labeled(1)], [item(1)])
    assert len(rows) == 1
    assert rows[0]["in_labeled"] is True
    assert rows[0]["is_duplicate"] is True
    assert stats["in_both"] == 1
    assert stats["only_duplicate"] == 0


def test_labeled_text_is_kept_and_difference_is_counted():
    rows, stats = merge_pool([labeled(1, body="old body")], [item(1, body="edited later")])
    assert rows[0]["body"] == "old body"
    assert stats["text_differs"] == 1


def test_identical_text_is_not_counted_as_different():
    _, stats = merge_pool([labeled(1)], [item(1)])
    assert stats["text_differs"] == 0


def test_pull_requests_are_dropped_and_counted():
    rows, stats = merge_pool([], [item(5, pr=True), item(6)])
    assert [r["number"] for r in rows] == [6]
    assert stats["dropped_pull_request"] == 1


def test_repeated_number_in_duplicate_pages_counts_once():
    rows, stats = merge_pool([labeled(1)], [item(7), item(7)])
    assert len(rows) == 2
    assert stats["repeat_in_duplicate_pages"] == 1
    assert stats["duplicate_issues"] == 1


def test_rows_are_sorted_by_time_then_number():
    rows, _ = merge_pool(
        [labeled(3, "2021-01-01T00:00:00Z"), labeled(2, "2020-01-01T00:00:00Z")],
        [item(1, "2020-01-01T00:00:00Z")],
    )
    assert [r["number"] for r in rows] == [1, 2, 3]


def test_missing_title_and_body_become_empty_strings():
    rows, _ = merge_pool([], [item(9, title=None, body=None)])
    assert rows[0]["title"] == ""
    assert rows[0]["body"] == ""


def test_row_count_identity():
    rows, stats = merge_pool([labeled(1), labeled(2)], [item(2), item(3), item(4, pr=True)])
    assert len(rows) == stats["labeled_rows"] + stats["only_duplicate"]


def test_cutoff_check_allows_the_cutoff_and_rejects_later():
    assert check_cutoff([labeled(1, CUTOFF)]) == CUTOFF
    with pytest.raises(ValueError):
        check_cutoff([labeled(1, "2026-10-21T04:32:35Z")])
