"""Scores the dummy baseline and Model A on the test split once and logs the runs to MLflow.
Refuses to run if a test run already exists, so the test set is only ever scored once.
"""

from collections import Counter

import mlflow

from ml.baseline.log_runs import CHOSEN_C, CHOSEN_CLASS_WEIGHT, log_run
from ml.baseline.model_a import build_model, build_texts
from ml.data.split_dataset import PROCESSED, read_rows
from ml.eval.metrics import evaluate


def main():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("issuepilot-labeler")

    existing = mlflow.search_runs(
        experiment_names=["issuepilot-labeler"],
        filter_string="params.split = 'test'",
    )
    if len(existing) > 0:  # the test split is scored once; a second look would make it a tuning set
        print("Test has already been scored. Not running again.")
        return

    train = read_rows(PROCESSED / "train.jsonl")
    test = read_rows(PROCESSED / "test.jsonl")
    y_train = [r["label"] for r in train]
    y_test = [r["label"] for r in test]
    common = {"split": "test", "n_train": len(train), "n_eval": len(test)}

    majority = Counter(y_train).most_common(1)[0][0]
    log_run("dummy-majority-test", {**common, "model": "dummy", "strategy": majority},
            y_test, [majority] * len(test))

    for strip in (False, True):
        model = build_model(C=CHOSEN_C, class_weight=CHOSEN_CLASS_WEIGHT)
        model.fit(build_texts(train, strip), y_train)
        y_pred = model.predict(build_texts(test, strip))

        name = "stripped" if strip else "kept"
        params = {**common, "model": "tfidf_logreg", "strip_template": strip, "C": CHOSEN_C,
                  "class_weight": str(CHOSEN_CLASS_WEIGHT),
                  "ngram_range": "(1, 2)", "min_df": 5, "sublinear_tf": True}
        log_run(f"model-a-{name}-test", params, y_test, y_pred)
        evaluate(y_test, y_pred, name=f"Model A, template {name.upper()} (TEST)")


if __name__ == "__main__":
    main()
