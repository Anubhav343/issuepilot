"""Reloads Model B's best checkpoint and re-scores val to confirm it reproduces the recorded macro-F1.
Also asserts the prediction path tokenizes text exactly as training did, and that probabilities sum to 1.
"""

import json
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score

from ml.data.split_dataset import PROCESSED
from ml.eval.metrics import LABELS
from ml.finetune.data import IssueDataset, load_jsonl
from ml.finetune.predict import MAX_LENGTH, encode, load_b, predict_proba_b

RUN = Path("artifacts/run1_b16_len512")


def main():
    val = load_jsonl(PROCESSED / "val.jsonl")
    titles = [r["title"] for r in val]
    bodies = [r["body"] for r in val]
    model, tokenizer, device = load_b(RUN / "best")

    ds = IssueDataset(val[:200], tokenizer, MAX_LENGTH)
    assert encode(tokenizer, titles[:200], bodies[:200]) == ds.input_ids, "text preparation differs"

    probs = predict_proba_b(model, tokenizer, device, titles, bodies)
    assert np.allclose(probs.sum(axis=1), 1.0, atol=1e-4)
    y_true = [LABELS.index(r["label"]) for r in val]
    macro = f1_score(y_true, probs.argmax(axis=1), labels=list(range(len(LABELS))),
                     average="macro", zero_division=0)
    recorded = json.loads((RUN / "metrics.json").read_text())["best_val_macro_f1"]
    print(f"reloaded macro-F1 {macro:.4f} | recorded {recorded:.4f} | difference {abs(macro - recorded):.5f}")
    assert abs(macro - recorded) < 0.003


if __name__ == "__main__":
    main()
