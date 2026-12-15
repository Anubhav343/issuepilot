"""Measures how often a predicted label is right at each confidence cutoff: probabilities and true labels in, one row per cutoff and class out.
Run it on the validation split only; the test split is spent and must not be used to choose a cutoff.
"""

import numpy as np

from ml.eval.metrics import LABELS

DEFAULT_CUTOFFS = (0.5, 0.6, 0.7, 0.8, 0.9)
NAME = "issuepilot-labeler"


def precision_by_cutoff(y_true, probs, cutoffs=DEFAULT_CUTOFFS):
    y_true = np.asarray(y_true)
    probs = np.asarray(probs)
    predicted = probs.argmax(axis=1)
    confidence = probs.max(axis=1)
    correct = predicted == y_true
    scopes = [("all", np.ones(len(y_true), dtype=bool))]
    scopes += [(label, predicted == i) for i, label in enumerate(LABELS)]

    rows = []
    for cutoff in cutoffs:
        kept = confidence >= cutoff
        for name, in_scope in scopes:
            chosen = kept & in_scope
            labeled = int(chosen.sum())
            rows.append(
                {
                    "cutoff": cutoff,
                    "label": name,
                    "labeled": labeled,
                    "coverage": labeled / len(y_true) if len(y_true) else 0.0,
                    "precision": float(correct[chosen].mean()) if labeled else None,
                }
            )
    return rows


def main():
    import mlflow
    import mlflow.pyfunc
    import pandas as pd

    from ml.data.split_dataset import PROCESSED
    from ml.finetune.data import load_jsonl

    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    val = load_jsonl(PROCESSED / "val.jsonl")
    df = pd.DataFrame({"title": [r["title"] for r in val], "body": [r["body"] for r in val]})
    y_true = np.array([LABELS.index(r["label"]) for r in val])
    probs = mlflow.pyfunc.load_model(f"models:/{NAME}@champion").predict(df).to_numpy()

    print(f"{len(val):,} validation issues, champion model")
    print(f"{'cutoff':>6} {'label':>9} {'labeled':>8} {'coverage':>9} {'precision':>10}")
    for r in precision_by_cutoff(y_true, probs):
        precision = "-" if r["precision"] is None else f"{r['precision']:.3f}"
        print(f"{r['cutoff']:>6.2f} {r['label']:>9} {r['labeled']:>8} {r['coverage']:>9.3f} {precision:>10}")


if __name__ == "__main__":
    main()
