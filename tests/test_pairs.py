"""Tests for duplicate-pair building: edge resolution, clusters, query answers and split boundaries."""

from ml.retrieval.pairs import (
    assign_split,
    build_queries,
    find_clusters,
    resolve_edges,
)


def keys_for(*numbers):
    return {n: (f"2020-01-{n:02d}T00:00:00Z", n) for n in numbers}


def record(number, body=None, error=None, bot=False):
    if error:
        return {"number": number, "error": error}
    comments = []
    if body is not None:
        user = {"login": "x[bot]", "type": "Bot"} if bot else {"login": "dev", "type": "User"}
        comments.append({"user": user, "body": body})
    return {"number": number, "comments": comments}


def test_resolve_counts_each_kind_of_record():
    keys = keys_for(1, 2, 3, 4, 5)
    records = [
        record(2, "/duplicate of #1"),
        record(3, "nothing useful"),
        record(4, error=404),
        record(5, "/duplicate of #99"),
    ]
    edges, stats = resolve_edges(records, keys)
    assert edges == [(2, 1)]
    assert stats["records"] == 4
    assert stats["resolved"] == 2
    assert stats["unresolved"] == 1
    assert stats["gone_404_410"] == 1
    assert stats["original_not_in_pool"] == 1


def test_bot_comments_do_not_resolve():
    edges, stats = resolve_edges([record(2, "/duplicate of #1", bot=True)], keys_for(1, 2))
    assert edges == []
    assert stats["unresolved"] == 1


def test_original_that_is_newer_is_counted():
    edges, stats = resolve_edges([record(1, "/duplicate of #2")], keys_for(1, 2))
    assert edges == [(1, 2)]
    assert stats["original_is_newer"] == 1


def test_several_statements_are_counted_and_last_wins():
    body = "/duplicate of #1\n/duplicate of #2"
    edges, stats = resolve_edges([record(3, body)], keys_for(1, 2, 3))
    assert edges == [(3, 2)]
    assert stats["resolved_with_several_statements"] == 1


def test_clusters_join_chains_and_keep_others_apart():
    clusters = find_clusters([(3, 2), (2, 1), (11, 10)])
    assert sorted(sorted(c) for c in clusters) == [[1, 2, 3], [10, 11]]


def test_simple_pair_makes_one_query():
    keys = keys_for(1, 2)
    rows = build_queries([(2, 1)], keys)
    assert len(rows) == 1
    assert rows[0]["query"] == 2
    assert rows[0]["answers"] == [1]
    assert rows[0]["strict_answers"] == [1]


def test_chain_gives_every_older_member_as_an_answer():
    keys = keys_for(1, 2, 3)
    rows = {r["query"]: r for r in build_queries([(3, 2), (2, 1)], keys)}
    assert set(rows) == {2, 3}
    assert rows[3]["answers"] == [1, 2]
    assert rows[3]["strict_answers"] == [2]
    assert rows[2]["answers"] == [1]
    assert rows[3]["cluster_size"] == 3


def test_two_duplicates_of_one_original_are_answers_for_each_other():
    keys = keys_for(1, 2, 3)
    rows = {r["query"]: r for r in build_queries([(2, 1), (3, 1)], keys)}
    assert rows[3]["answers"] == [1, 2]
    assert rows[3]["strict_answers"] == [1]


def test_forward_pointing_link_makes_the_newer_issue_the_query():
    keys = keys_for(1, 2)
    rows = build_queries([(1, 2)], keys)
    assert rows[0]["query"] == 2
    assert rows[0]["answers"] == [1]


def test_answers_are_always_older_than_the_query():
    keys = keys_for(1, 2, 3, 4, 5)
    for row in build_queries([(1, 4), (4, 2), (5, 3), (3, 2)], keys):
        for answer in row["answers"]:
            assert keys[answer] < keys[row["query"]]


def test_assign_split_boundaries():
    val_start, test_start = ("2020-05-01", 50), ("2020-09-01", 90)
    assert assign_split(("2020-04-30", 1), val_start, test_start) == "train"
    assert assign_split(val_start, val_start, test_start) == "val"
    assert assign_split(("2020-08-31", 1), val_start, test_start) == "val"
    assert assign_split(test_start, val_start, test_start) == "test"
