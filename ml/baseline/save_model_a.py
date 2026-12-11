"""Trains Model A on train, saves it to artifacts/model_a.joblib and checks the reloaded copy predicts identically.
The bundle stores strip_template with the pipeline, so inference cannot use the wrong text setup.
"""

from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import f1_score

from ml.baseline.log_runs import CHOSEN_C, CHOSEN_CLASS_WEIGHT
from ml.baseline.model_a import build_model, build_texts
from ml.data.split_dataset import PROCESSED, read_rows
from ml.eval.metrics import LABELS

ARTIFACTS = Path("artifacts")
MODEL_PATH = ARTIFACTS / "model_a.joblib"
STRIP_TEMPLATE = False  # template kept versus stripped is a tie within noise; the kept variant is saved


def main():
    ARTIFACTS.mkdir(exist_ok=True)

    train = read_rows(PROCESSED / "train.jsonl")
    val = read_rows(PROCESSED / "val.jsonl")

    model = build_model(C=CHOSEN_C, class_weight=CHOSEN_CLASS_WEIGHT)
    model.fit(build_texts(train, STRIP_TEMPLATE), [r["label"] for r in train])

    bundle = {"pipeline": model, "strip_template": STRIP_TEMPLATE}
    joblib.dump(bundle, MODEL_PATH)
    print(f"saved {MODEL_PATH} ({MODEL_PATH.stat().st_size / 1e6:.1f} MB)")

    loaded = joblib.load(MODEL_PATH)
    texts = build_texts(val, loaded["strip_template"])
    before = model.predict(texts)
    after = loaded["pipeline"].predict(texts)
    assert np.array_equal(before, after), "reloaded model predicts differently"

    y_val = [r["label"] for r in val]
    macro = f1_score(y_val, after, labels=LABELS, average="macro", zero_division=0)
    print(f"round trip OK on {len(val):,} val issues; val macro-F1 {macro:.3f}")


if __name__ == "__main__":
    main()
