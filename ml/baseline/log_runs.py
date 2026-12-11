"""Logs the dummy baseline and Model A (template kept and stripped) on val to MLflow: metrics and confusion matrix per run.
The chosen C and class weight live here, so later scripts reuse the same settings.
"""

from collections import Counter

import mlflow
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from ml.baseline.model_a import build_model, build_texts
from ml.data.split_dataset import PROCESSED, read_rows
from ml.eval.metrics import LABELS

CHOSEN_C = 2.0  # val macro-F1 plateaus from C 1.75 to 3.0
CHOSEN_CLASS_WEIGHT = None  # balanced weights lowered val macro-F1 at every C


def score(y_true, y_pred):
    """Return (metrics dict, confusion matrix) for one set of predictions."""
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=LABELS, zero_division=0)
    metrics = {"macro_f1": float(f.mean())}
    for i, label in enumerate(LABELS):
        metrics[f"{label}_precision"] = float(p[i])
        metrics[f"{label}_recall"] = float(r[i])
        metrics[f"{label}_f1"] = float(f[i])
    return metrics, confusion_matrix(y_true, y_pred, labels=LABELS)


def log_run(run_name, params, y_true, y_pred):
    metrics, cm = score(y_true, y_pred)
    with mlflow.start_run(run_name=run_name):
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        mlflow.log_text(str(cm), "confusion_matrix.txt")
    print(f"{run_name}: macro-F1 {metrics['macro_f1']:.3f}, "
          f"question precision {metrics['question_precision']:.3f}, "
          f"question recall {metrics['question_recall']:.3f}")


def main():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("issuepilot-labeler")

    train = read_rows(PROCESSED / "train.jsonl")
    val = read_rows(PROCESSED / "val.jsonl")
    y_train = [r["label"] for r in train]
    y_val = [r["label"] for r in val]
    common = {"split": "val", "n_train": len(train), "n_eval": len(val)}

    majority = Counter(y_train).most_common(1)[0][0]
    log_run("dummy-majority", {**common, "model": "dummy", "strategy": majority},
            y_val, [majority] * len(val))

    for strip in (False, True):
        model = build_model(C=CHOSEN_C, class_weight=CHOSEN_CLASS_WEIGHT)
        model.fit(build_texts(train, strip), y_train)
        y_pred = model.predict(build_texts(val, strip))
        params = {**common, "model": "tfidf_logreg", "strip_template": strip, "C": CHOSEN_C,
                  "class_weight": str(CHOSEN_CLASS_WEIGHT),
                  "ngram_range": "(1, 2)", "min_df": 5, "sublinear_tf": True}
        log_run(f"model-a-{'stripped' if strip else 'kept'}-val", params, y_val, y_pred)


if __name__ == "__main__":
    main()
