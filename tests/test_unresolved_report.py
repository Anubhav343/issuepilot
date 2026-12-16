"""Tests for the unresolved-duplicate report: reasons and the per-year counts."""

from ml.retrieval.unresolved_report import why_unresolved, yearly_table


def comment(body, bot=False):
    return {"user": {"login": "x", "type": "Bot" if bot else "User"}, "body": body}


def test_reasons():
    assert why_unresolved([]) == "no comments at all"
    assert why_unresolved([comment("closing as duplicate", bot=True)]).startswith("a bot comment")
    assert why_unresolved([comment("this is a Duplicate, I think")]).startswith("a person")
    assert why_unresolved([comment("thanks")]) == "comments never mention 'duplicate'"


def test_bot_mention_wins_over_person_mention():
    comments = [comment("duplicate?"), comment("closing as duplicate", bot=True)]
    assert why_unresolved(comments).startswith("a bot comment")


def test_yearly_table_counts():
    created = {1: "2020-01-01T00:00:00Z", 2: "2020-06-01T00:00:00Z", 3: "2021-01-01T00:00:00Z", 9: "2019-01-01T00:00:00Z"}
    records = [
        {"number": 1, "comments": [comment("/duplicate of #9")]},
        {"number": 2, "comments": [comment("/duplicate of #77")]},
        {"number": 3, "comments": []},
        {"number": 4, "error": 404},
    ]
    table = yearly_table([r for r in records if "error" not in r], created, {1, 2, 3, 9})
    assert table["2020"]["total"] == 2
    assert table["2020"]["resolved"] == 2
    assert table["2020"]["original_in_pool"] == 1
    assert table["2021"]["total"] == 1
    assert table["2021"]["resolved"] == 0
