"""Tests for threshold selection: precision-recall points, tie handling, threshold choice and negative sampling."""

import numpy as np

from ml.retrieval.threshold import (
    choose_threshold,
    metrics_at,
    negative_rows,
    pr_points,
    top1,
)


def pool_row(number, created, is_duplicate=False):
    return {"number": number, "created_at": created, "is_duplicate": is_duplicate}


def test_pr_points_precision_and_recall_by_threshold():
    scores = np.array([0.9, 0.8, 0.7, 0.6])
    correct = np.array([True, False, True, False])
    thresholds, precision, recall, predicted = pr_points(scores, correct, n_positives=4)
    assert thresholds.tolist() == [0.9, 0.8, 0.7, 0.6]
    assert precision.tolist() == [1.0, 0.5, 2 / 3, 0.5]
    assert recall.tolist() == [0.25, 0.25, 0.5, 0.5]
    assert predicted.tolist() == [1, 2, 3, 4]


def test_pr_points_groups_tied_scores_into_one_threshold():
    scores = np.array([0.9, 0.5, 0.5, 0.5])
    correct = np.array([True, True, False, False])
    thresholds, precision, _, predicted = pr_points(scores, correct, n_positives=2)
    assert thresholds.tolist() == [0.9, 0.5]
    assert predicted.tolist() == [1, 4]
    assert precision.tolist() == [1.0, 0.5]


def test_choose_threshold_takes_lowest_threshold_that_still_meets_the_target():
    thresholds = np.array([0.9, 0.8, 0.7, 0.6])
    precision = np.array([1.0, 0.97, 0.95, 0.90])
    recall = np.array([0.1, 0.3, 0.5, 0.6])
    predicted = np.array([50, 100, 200, 300])
    assert choose_threshold(thresholds, precision, recall, predicted, 0.95) == 2


def test_choose_threshold_ignores_points_with_too_few_flags():
    thresholds = np.array([0.9, 0.8])
    precision = np.array([1.0, 0.80])
    recall = np.array([0.001, 0.3])
    predicted = np.array([3, 100])
    assert choose_threshold(thresholds, precision, recall, predicted, 0.95) is None


def test_metrics_at_counts_wrong_top1_as_a_false_flag():
    scores = np.array([0.9, 0.8, 0.7, 0.2])
    correct = np.array([True, False, False, False])
    result = metrics_at(scores, correct, n_positives=2, threshold=0.75)
    assert result["predictions"] == 2
    assert result["true_positives"] == 1
    assert result["precision"] == 0.5
    assert result["recall"] == 0.5


def test_metrics_at_with_no_flags():
    result = metrics_at(np.array([0.1]), np.array([True]), n_positives=1, threshold=0.5)
    assert result["predictions"] == 0
    assert np.isnan(result["precision"])
    assert result["recall"] == 0.0


def test_negative_rows_skip_duplicates_and_cluster_members_and_other_splits():
    rows = [
        pool_row(1, "2020-01-01T00:00:00Z"),
        pool_row(2, "2020-06-01T00:00:00Z"),
        pool_row(3, "2020-06-02T00:00:00Z", is_duplicate=True),
        pool_row(4, "2020-06-03T00:00:00Z"),
        pool_row(5, "2020-12-01T00:00:00Z"),
    ]
    val_start = ("2020-05-01T00:00:00Z", 0)
    test_start = ("2020-09-01T00:00:00Z", 0)
    assert negative_rows(rows, {4}, "val", val_start, test_start) == [1]
    assert negative_rows(rows, set(), "train", val_start, test_start) == [0]
    assert negative_rows(rows, set(), "test", val_start, test_start) == [4]


def test_top1_returns_best_older_issue_and_score():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0], [0.8, 0.6]], dtype=np.float32)
    numbers = np.array([10, 20, 30])
    found, scores = top1(vectors, numbers, [2])
    assert found.tolist() == [10]
    assert abs(scores[0] - 0.8) < 1e-6
