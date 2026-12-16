"""Scores the test split once through the registry (Model A at alias baseline, then Model B at challenger) and saves the probabilities.
Refuses to run if test_predictions.npz exists, and stops before Model B sees test if A fails to reproduce its Phase 1 score.
"""

import os
from pathlib import Path

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from ml.data.split_dataset import PROCESSED
from ml.eval.metrics import LABELS
from ml.finetune.data import load_jsonl

NAME = "issuepilot-labeler"
PREDICTIONS = Path("artifacts/test_predictions.npz")
EXPECTED_ISSUES = 12_410  # guards against scoring a test file that changed since the split
A_RUN_NAME = "model-a-kept-test"
A_TOLERANCE = 0.001


def macro_f1(y_true, probs):
    return float(f1_score(y_true, probs.argmax(axis=1), labels=list(range(len(LABELS))),
                          average="macro", zero_division=0))


def phase1_a_score():
    exp = mlflow.get_experiment_by_name("issuepilot-labeler")
    found = mlflow.search_runs(experiment_ids=[exp.experiment_id],
                               filter_string=f"tags.mlflow.runName = '{A_RUN_NAME}'")
    assert len(found) == 1, f"expected one run named {A_RUN_NAME}, found {len(found)}"
    return float(found.iloc[0]["metrics.macro_f1"])


def main():
    if PREDICTIONS.exists():
        print(f"{PREDICTIONS} already exists: test has been scored. Not running again.")
        return

    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    test = load_jsonl(PROCESSED / "test.jsonl")
    assert len(test) == EXPECTED_ISSUES, f"test has {len(test)} issues, expected {EXPECTED_ISSUES}"
    df = pd.DataFrame({"title": [r["title"] for r in test], "body": [r["body"] for r in test]})
    y_true = np.array([LABELS.index(r["label"]) for r in test])
    counts = {label: int((y_true == i).sum()) for i, label in enumerate(LABELS)}
    print(f"{len(test):,} test issues, label counts {counts}")

    probs_a = mlflow.pyfunc.load_model(f"models:/{NAME}@baseline").predict(df).to_numpy()
    f1_a, expected_a = macro_f1(y_true, probs_a), phase1_a_score()
    print(f"Model A (registry, alias baseline): test macro-F1 {f1_a:.4f} | Phase 1 logged {expected_a:.4f}")
    if abs(f1_a - expected_a) > A_TOLERANCE:
        print("A does not reproduce its Phase 1 score. Stopping before Model B sees the test set.")
        return

    probs_b = mlflow.pyfunc.load_model(f"models:/{NAME}@challenger").predict(df).to_numpy()
    assert probs_a.shape == probs_b.shape == (len(test), len(LABELS))
    tmp = PREDICTIONS.with_name("test_predictions.tmp.npz")
    np.savez(tmp, y_true=y_true, probs_a=probs_a, probs_b=probs_b)
    os.replace(tmp, PREDICTIONS)  # atomic rename, so a crash never leaves a half-written file that blocks reruns wrongly
    print(f"Saved {PREDICTIONS}. Test is now spent for Model B.")
    print(f"Model B (registry, alias challenger): test macro-F1 {macro_f1(y_true, probs_b):.4f}")
    print("Next: python -m ml.eval.bootstrap_gap, then python -m ml.serving.log_test_b")


if __name__ == "__main__":
    main()
