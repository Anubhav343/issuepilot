"""Tests for the label-precision table: counts, coverage and precision per cutoff and class."""

import numpy as np

from ml.eval.label_precision import precision_by_cutoff

PROBS = np.array(
    [
        [0.9, 0.05, 0.05],
        [0.6, 0.3, 0.1],
        [0.2, 0.7, 0.1],
        [0.1, 0.2, 0.7],
        [0.4, 0.35, 0.25],
    ]
)
Y_TRUE = np.array([0, 1, 1, 0, 0])


def pick(rows, cutoff, label):
    return next(r for r in rows if r["cutoff"] == cutoff and r["label"] == label)


def test_all_rows_count_what_passes_the_cutoff():
    rows = precision_by_cutoff(Y_TRUE, PROBS, cutoffs=(0.5, 0.8))
    low, high = pick(rows, 0.5, "all"), pick(rows, 0.8, "all")
    assert (low["labeled"], low["precision"], low["coverage"]) == (4, 0.5, 0.8)
    assert (high["labeled"], high["precision"], high["coverage"]) == (1, 1.0, 0.2)


def test_per_class_rows_follow_the_predicted_label():
    rows = precision_by_cutoff(Y_TRUE, PROBS, cutoffs=(0.5,))
    assert (pick(rows, 0.5, "bug")["labeled"], pick(rows, 0.5, "bug")["precision"]) == (2, 0.5)
    assert pick(rows, 0.5, "feature")["precision"] == 1.0
    assert pick(rows, 0.5, "question")["precision"] == 0.0


def test_empty_selection_has_no_precision():
    rows = precision_by_cutoff(Y_TRUE, PROBS, cutoffs=(0.95,))
    assert pick(rows, 0.95, "all")["labeled"] == 0
    assert pick(rows, 0.95, "all")["precision"] is None
