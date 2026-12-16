"""Replays Model B's saved metrics.json files into MLflow as val runs: params, per-epoch metrics, best-epoch scores.
Idempotent: a run name that already exists is skipped, so reruns never create duplicates.
"""

import json
import math
import subprocess
from pathlib import Path

import mlflow

from ml.eval.metrics import LABELS

EXPERIMENT = "issuepilot-labeler"

RUNS = [
    ("model-b-seed42-val", Path("artifacts/run1_b16_len512")),
    ("model-b-seed43-val", Path("artifacts/run2_seed43")),
]


def run_exists(run_name):
    exp = mlflow.get_experiment_by_name(EXPERIMENT)
    found = mlflow.search_runs(
        experiment_ids=[exp.experiment_id],
        filter_string=f"tags.mlflow.runName = '{run_name}'",
    )
    return len(found) > 0


def git_commit():
    return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()


def replay(run_name, folder):
    data = json.loads((folder / "metrics.json").read_text())
    cfg, history = data["config"], data["history"]

    best = max(history, key=lambda h: h["val_macro_f1"])
    assert math.isclose(best["val_macro_f1"], data["best_val_macro_f1"])

    with mlflow.start_run(run_name=run_name):
        mlflow.log_params({**cfg, "model": "distilbert_finetune", "split": "val",
                           "best_epoch": best["epoch"], "epochs_run": len(history)})

        for h in history:
            mlflow.log_metrics(
                {"train_loss": h["train_loss"], "val_loss": h["val_loss"],
                 "val_macro_f1": h["val_macro_f1"], "epoch_seconds": h["seconds"],
                 "peak_gpu_gb": h["peak_gpu_gb"]},
                step=h["epoch"])

        mlflow.log_metrics({"macro_f1": best["val_macro_f1"], "accuracy": best["val_accuracy"],
                            **{f"{label}_f1": best["val_f1_per_class"][label] for label in LABELS}})

        mlflow.set_tags({
            "model": "B",
            "trained_on": "local-rtx5050",
            "logged_via": "replay",  # logged after training from metrics.json, not live
            "source_folder": str(folder),
            "code_commit_at_replay": git_commit(),
        })
        mlflow.log_artifact(str(folder / "metrics.json"))

    print(f"{run_name}: best epoch {best['epoch']}, macro-F1 {best['val_macro_f1']:.4f}")


def main():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment(EXPERIMENT)
    for run_name, folder in RUNS:
        if run_exists(run_name):
            print(f"{run_name}: already logged, skipping")
            continue
        replay(run_name, folder)


if __name__ == "__main__":
    main()
