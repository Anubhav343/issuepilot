"""Tests for the paired bootstrap: agreement with sklearn, the champion rule and seed reproducibility."""

import numpy as np
from sklearn.metrics import f1_score

from ml.eval.bootstrap_gap import _macro_f1, _masks, paired_bootstrap


def noisy_copy(y, error_rate, rng):
    wrong = rng.random(len(y)) < error_rate
    return np.where(wrong, rng.integers(0, 3, len(y)), y)


def test_fast_macro_f1_matches_sklearn():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 3, 400)
    p = noisy_copy(y, 0.3, rng)
    fast = _macro_f1(_masks(y, p), np.arange(400)[None, :])[0]
    assert np.isclose(fast, f1_score(y, p, labels=[0, 1, 2], average="macro", zero_division=0))


def test_identical_models_have_zero_gap_and_keep_a():
    rng = np.random.default_rng(2)
    y = rng.integers(0, 3, 500)
    p = noisy_copy(y, 0.3, rng)
    r = paired_bootstrap(y, p, p, n_resamples=200)
    assert r["low"] == 0 and r["high"] == 0 and r["gap"] == 0
    assert r["champion"] == "A"


def test_clearly_better_b_becomes_champion():
    rng = np.random.default_rng(3)
    y = rng.integers(0, 3, 1000)
    r = paired_bootstrap(y, noisy_copy(y, 0.6, rng), noisy_copy(y, 0.1, rng), n_resamples=500)
    assert r["low"] > 0 and r["champion"] == "B"


def test_worse_b_keeps_a():
    rng = np.random.default_rng(4)
    y = rng.integers(0, 3, 1000)
    r = paired_bootstrap(y, noisy_copy(y, 0.1, rng), noisy_copy(y, 0.6, rng), n_resamples=500)
    assert r["high"] < 0 and r["champion"] == "A"


def test_tiny_edge_on_few_issues_is_not_enough():
    rng = np.random.default_rng(5)
    y = rng.integers(0, 3, 30)
    a, b = y.copy(), y.copy()
    a[0:6] = (y[0:6] + 1) % 3
    b[6:11] = (y[6:11] + 1) % 3
    r = paired_bootstrap(y, a, b, n_resamples=2000)
    assert r["low"] < 0 and r["champion"] == "A"


def test_same_seed_gives_same_result():
    rng = np.random.default_rng(6)
    y = rng.integers(0, 3, 300)
    a, b = noisy_copy(y, 0.3, rng), noisy_copy(y, 0.2, rng)
    assert paired_bootstrap(y, a, b, n_resamples=300) == paired_bootstrap(y, a, b, n_resamples=300)
