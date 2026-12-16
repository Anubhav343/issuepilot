"""Logs Model B's test-set metrics to MLflow from the saved test predictions, once.
Skips if the run already exists, so the spent test split is never scored or logged twice.
"""

import subprocess
from pathlib import Path

import mlflow
import numpy as np

from ml.baseline.log_runs import log_run
from ml.eval.metrics import LABELS

PREDICTIONS = Path("artifacts/test_predictions.npz")
RUN_NAME = "model-b-seed42-test"


def main():
    if not PREDICTIONS.exists():
        print(f"{PREDICTIONS} not found. Score the test set first.")
        return
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("issuepilot-labeler")
    existing = mlflow.search_runs(experiment_names=["issuepilot-labeler"],
                                  filter_string=f"tags.mlflow.runName = '{RUN_NAME}'")
    if len(existing) > 0:
        print(f"{RUN_NAME} already logged. Skipping.")
        return

    saved = np.load(PREDICTIONS)
    y_true = [LABELS[i] for i in saved["y_true"]]
    y_pred = [LABELS[i] for i in saved["probs_b"].argmax(axis=1)]
    commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    params = {"split": "test", "n_eval": len(y_true), "model": "distilbert_finetune",
              "checkpoint": "run1_b16_len512", "registry_version": 2, "scored_via": "registry alias challenger",
              "code_commit": commit}
    log_run(RUN_NAME, params, y_true, y_pred)


if __name__ == "__main__":
    main()
