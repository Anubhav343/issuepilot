"""Tests for the gate fixture sampling: balance per class, repeatability, time order and the too-few-issues guard."""

import pytest

from ml.eval.build_gate_fixture import sample_per_class
from ml.eval.metrics import LABELS


def make_rows(per_label=30):
    rows = []
    for label in LABELS:
        for i in range(per_label):
            rows.append({"number": len(rows), "created_at": f"2024-01-{i % 28 + 1:02d}T00:00:00Z",
                         "title": label, "body": "", "label": label})
    return rows


def test_the_sample_has_the_same_count_for_every_class():
    sample = sample_per_class(make_rows(), 10, seed=1)
    assert [sum(r["label"] == label for r in sample) for label in LABELS] == [10, 10, 10]


def test_the_same_seed_gives_the_same_sample_and_another_seed_a_different_one():
    rows = make_rows()
    assert sample_per_class(rows, 10, seed=1) == sample_per_class(list(reversed(rows)), 10, seed=1)
    assert sample_per_class(rows, 10, seed=1) != sample_per_class(rows, 10, seed=2)


def test_the_sample_is_in_time_order():
    sample = sample_per_class(make_rows(), 10, seed=1)
    keys = [(r["created_at"], r["number"]) for r in sample]
    assert keys == sorted(keys)


def test_too_few_issues_in_a_class_is_an_error():
    with pytest.raises(ValueError, match="need 40"):
        sample_per_class(make_rows(per_label=30), 40, seed=1)
