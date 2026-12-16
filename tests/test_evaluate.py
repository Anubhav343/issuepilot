"""Tests for the retrieval evaluation helpers: top-k over older rows, ranks, recall and alignment."""

import numpy as np
import pytest

from ml.retrieval.evaluate import (
    check_alignment,
    evaluate_queries,
    first_correct_rank,
    per_cluster_recall,
    recall_at,
    topk_older,
)


def unit_vectors(n, dim=8, seed=0):
    rng = np.random.default_rng(seed)
    vectors = rng.normal(size=(n, dim)).astype(np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def brute_force(vectors, row, k):
    scores = [(float(vectors[row] @ vectors[j]), j) for j in range(row)]
    scores.sort(reverse=True)
    return [j for _, j in scores[:k]]


def test_topk_matches_a_plain_loop_and_only_returns_older_rows():
    vectors = unit_vectors(60)
    rows = [5, 30, 59, 12]
    top_rows, top_scores = topk_older(vectors, rows, k=7, batch_size=3)
    for i, row in enumerate(rows):
        expected = brute_force(vectors, row, 7)
        found = [j for j in top_rows[i] if j >= 0]
        assert found == expected
        assert all(j < row for j in found)
        assert list(top_scores[i][: len(found)]) == sorted(top_scores[i][: len(found)], reverse=True)


def test_query_never_returns_itself():
    vectors = unit_vectors(20)
    top_rows, _ = topk_older(vectors, [10], k=5)
    assert 10 not in top_rows[0]


def test_fewer_older_rows_than_k_pads_with_minus_one():
    vectors = unit_vectors(10)
    top_rows, top_scores = topk_older(vectors, [3], k=6)
    assert sorted(top_rows[0][:3].tolist()) == [0, 1, 2]
    assert top_rows[0][3:].tolist() == [-1, -1, -1]
    assert np.isneginf(top_scores[0][3:]).all()


def test_first_row_has_no_candidates():
    vectors = unit_vectors(5)
    top_rows, _ = topk_older(vectors, [0], k=3)
    assert top_rows[0].tolist() == [-1, -1, -1]


def test_first_correct_rank():
    assert first_correct_rank([9, 8, 7], {7}) == 3
    assert first_correct_rank([9, 8, 7], {9, 7}) == 1
    assert first_correct_rank([9, 8, 7], {1}) == 0
    assert first_correct_rank([-1, -1], {1}) == 0


def test_recall_at_counts_ranks_within_k():
    ranks = [1, 3, 0, 25]
    assert recall_at(ranks, ks=(1, 5, 20)) == {1: 0.25, 5: 0.5, 20: 0.5}


def test_per_cluster_recall_weights_clusters_equally():
    ranks = [1, 1, 1, 0]
    keys = [10, 10, 10, 20]
    assert recall_at(ranks, ks=(5,))[5] == 0.75
    assert per_cluster_recall(ranks, keys, ks=(5,))[5] == 0.5


def test_evaluate_queries_cluster_vs_strict():
    top_numbers = np.array([[7, 5, 1], [9, 8, 7]])
    queries = [
        {"answers": [1, 5], "strict_answers": [1]},
        {"answers": [3], "strict_answers": [3]},
    ]
    result = evaluate_queries(top_numbers, queries, ks=(1, 3))
    assert result["queries"] == 2
    assert result["cluster"] == {1: 0.0, 3: 0.5}
    assert result["strict"] == {1: 0.0, 3: 0.5}
    queries[0]["strict_answers"] = [5]
    assert evaluate_queries(top_numbers, queries, ks=(1, 3))["strict"] == {1: 0.0, 3: 0.5}


def test_alignment_check_accepts_same_order_and_rejects_others():
    check_alignment([1, 2, 3], [1, 2, 3])
    with pytest.raises(ValueError):
        check_alignment([1, 2], [1, 2, 3])
    with pytest.raises(ValueError):
        check_alignment([2, 1, 3], [1, 2, 3])
