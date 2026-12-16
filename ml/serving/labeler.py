"""MLflow pyfunc wrapper that serves Model A or Model B behind one interface: title and body columns in, class probabilities out.
Output columns always follow LABELS order, whatever order a model's own classes use.
"""

import joblib
import mlflow.pyfunc
import numpy as np
import pandas as pd

from ml.data.text import clean_text
from ml.eval.metrics import LABELS


def _as_text(column):
    return column.fillna("").astype(str).tolist()


class LabelerModel(mlflow.pyfunc.PythonModel):
    def __init__(self, kind):
        if kind not in ("A", "B"):
            raise ValueError(f"kind must be 'A' or 'B', got {kind!r}")
        self.kind = kind

    def load_context(self, context):
        if self.kind == "A":
            bundle = joblib.load(context.artifacts["model"])
            self.pipeline = bundle["pipeline"]
            self.strip_template = bundle["strip_template"]
        else:
            from ml.finetune.predict import load_b  # imported here so Model A serving does not need torch
            self.b_model, self.tokenizer, self.device = load_b(context.artifacts["checkpoint"])

    def predict(self, context, model_input, params=None):
        titles = _as_text(model_input["title"])
        bodies = _as_text(model_input["body"])
        if not titles:
            return pd.DataFrame(np.zeros((0, len(LABELS))), columns=LABELS)

        if self.kind == "A":
            texts = [clean_text(t, b, strip_template=self.strip_template)
                     for t, b in zip(titles, bodies)]
            raw = self.pipeline.predict_proba(texts)
            classes = list(self.pipeline.named_steps["clf"].classes_)
            probs = raw[:, [classes.index(label) for label in LABELS]]
        else:
            from ml.finetune.predict import predict_proba_b
            probs = predict_proba_b(self.b_model, self.tokenizer, self.device, titles, bodies)

        return pd.DataFrame(probs, columns=LABELS)
