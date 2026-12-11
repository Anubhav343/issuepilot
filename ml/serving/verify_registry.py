"""Loads the champion and challenger models from the registry and re-scores val against their recorded macro-F1.
Also checks the output columns, that probabilities sum to 1, that null text is accepted and that a missing column is rejected.
"""

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from sklearn.metrics import f1_score

from ml.data.split_dataset import PROCESSED
from ml.eval.metrics import LABELS
from ml.finetune.data import load_jsonl

NAME = "issuepilot-labeler"
EXPECTED = {"champion": 0.7802, "challenger": 0.8044}  # val macro-F1 recorded when each model was trained
TOLERANCE = 0.003


def main():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    client = MlflowClient()
    val = load_jsonl(PROCESSED / "val.jsonl")
    df = pd.DataFrame({"title": [r["title"] for r in val], "body": [r["body"] for r in val]})
    y_true = [LABELS.index(r["label"]) for r in val]

    for alias, expected in EXPECTED.items():
        version = client.get_model_version_by_alias(NAME, alias)
        model = mlflow.pyfunc.load_model(f"models:/{NAME}@{alias}")
        probs = model.predict(df)
        assert list(probs.columns) == LABELS
        assert np.allclose(probs.sum(axis=1), 1.0, atol=1e-4)
        macro = f1_score(y_true, probs.to_numpy().argmax(axis=1), labels=list(range(len(LABELS))),
                         average="macro", zero_division=0)
        print(f"{alias} -> version {version.version} ({version.tags.get('model_kind')}): "
              f"val macro-F1 {macro:.4f} (expected about {expected})")
        assert abs(macro - expected) < TOLERANCE

        odd = pd.DataFrame({"title": [None, "app crashes on startup"], "body": [None, None]})
        assert model.predict(odd).shape == (2, 3)

        try:
            model.predict(pd.DataFrame({"title": ["only a title"]}))
        except Exception as err:
            print(f"  missing column rejected: {type(err).__name__}")
        else:
            raise AssertionError("request without a body column was accepted")


if __name__ == "__main__":
    main()
