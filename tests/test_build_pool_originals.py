"""Tests for adding fetched originals to the pool and for loading the originals file."""

from ml.retrieval.build_pool import load_original_rows, merge_pool


def labeled(number, created="2020-01-01T00:00:00Z"):
    return {"number": number, "title": "t", "body": "b", "created_at": created, "state": "closed"}


def original(number, created="2019-01-01T00:00:00Z", body="orig body"):
    return {"number": number, "status": "ok", "title": "o", "body": body, "created_at": created, "state": "open", "labels": []}


def test_extra_original_is_added_and_marked():
    rows, stats = merge_pool([labeled(1)], [], [original(2)])
    row = {r["number"]: r for r in rows}[2]
    assert row["extra_original"] is True
    assert row["is_duplicate"] is False
    assert row["in_labeled"] is False
    assert stats["original_added"] == 1


def test_original_already_in_pool_is_not_added_twice():
    rows, stats = merge_pool([labeled(1)], [], [original(1, body="changed")])
    assert len(rows) == 1
    assert rows[0]["body"] == "b"
    assert rows[0]["extra_original"] is False
    assert stats["original_already_in_pool"] == 1
    assert stats["original_added"] == 0


def test_row_count_identity_with_originals():
    rows, stats = merge_pool([labeled(1)], [], [original(2), original(3), original(1)])
    assert len(rows) == stats["labeled_rows"] + stats["only_duplicate"] + stats["original_added"]


def test_originals_are_sorted_into_time_order():
    rows, _ = merge_pool([labeled(5, "2022-01-01T00:00:00Z")], [], [original(2, "2018-01-01T00:00:00Z")])
    assert [r["number"] for r in rows] == [2, 5]


def test_load_original_rows_keeps_only_usable_ones(tmp_path):
    path = tmp_path / "originals.jsonl"
    path.write_text(
        '{"number": 1, "status": "gone"}\n'
        '{"number": 2, "status": "pull_request"}\n'
        '{"number": 3, "status": "ok", "title": "t", "body": "b", "created_at": "2020-01-01T00:00:00Z", "state": "open", "labels": []}\n',
        encoding="utf-8",
    )
    assert [r["number"] for r in load_original_rows(path)] == [3]


def test_load_original_rows_without_a_file(tmp_path):
    assert load_original_rows(tmp_path / "missing.jsonl") == []
