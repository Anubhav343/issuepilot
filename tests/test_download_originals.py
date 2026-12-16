"""Tests for the originals downloader's pure helpers: missing numbers, issue classification and resume repair."""

import json

from ml.retrieval.download_originals import (
    CUTOFF,
    classify_issue,
    missing_numbers,
    read_done,
)


def comment(body, login="dev", kind="User"):
    return {"user": {"login": login, "type": kind}, "body": body}


def issue(**overrides):
    item = {
        "repository_url": "https://api.github.com/repos/microsoft/vscode",
        "title": "T",
        "body": "B",
        "created_at": "2020-01-01T00:00:00Z",
        "state": "closed",
        "labels": [{"name": "terminal"}, {"name": "important"}],
    }
    item.update(overrides)
    return item


def test_missing_numbers_returns_only_originals_outside_the_pool():
    records = [
        {"number": 10, "comments": [comment("/duplicate of #1")]},
        {"number": 11, "comments": [comment("/duplicate of #2")]},
        {"number": 12, "comments": [comment("/duplicate of #2")]},
        {"number": 13, "comments": [comment("no statement")]},
        {"number": 14, "error": 404},
        {"number": 15, "comments": [comment("/duplicate of #3", login="x[bot]", kind="Bot")]},
    ]
    assert missing_numbers(records, pool_numbers={1}) == [2]


def test_classify_usable_issue_keeps_text_and_label_names():
    record = classify_issue(7, issue())
    assert record["status"] == "ok"
    assert record["number"] == 7
    assert record["labels"] == ["terminal", "important"]
    assert record["body"] == "B"


def test_classify_missing_body_becomes_empty_string():
    assert classify_issue(7, issue(body=None))["body"] == ""


def test_classify_pull_request_other_repo_and_after_cutoff():
    assert classify_issue(7, issue(pull_request={}))["status"] == "pull_request"
    other = issue(repository_url="https://api.github.com/repos/microsoft/terminal")
    assert classify_issue(7, other)["status"] == "other_repo"
    assert classify_issue(7, issue(created_at="2026-10-21T04:32:35Z"))["status"] == "after_cutoff"
    assert classify_issue(7, issue(created_at=CUTOFF))["status"] == "ok"


def test_repo_check_is_case_insensitive():
    item = issue(repository_url="https://api.github.com/repos/Microsoft/vscode")
    assert classify_issue(7, item)["status"] == "ok"


def test_read_done_and_repair_of_half_written_line(tmp_path):
    path = tmp_path / "originals.jsonl"
    path.write_text(json.dumps({"number": 1, "status": "gone"}) + "\n" + '{"number": 2, "sta', encoding="utf-8")
    assert read_done(path) == {1}
    assert path.read_text(encoding="utf-8") == json.dumps({"number": 1, "status": "gone"}) + "\n"


def test_read_done_when_file_is_missing(tmp_path):
    assert read_done(tmp_path / "nope.jsonl") == set()
