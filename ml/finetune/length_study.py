"""Measures the token length of every train issue (title and body as a pair) to choose max_length for Model B.
Train only; prints percentiles, the share of issues over several caps, and per-class lengths.
"""

import numpy as np
from transformers import AutoTokenizer

from ml.eval.metrics import LABELS
from ml.finetune.data import MAX_BODY_CHARS, load_jsonl

MODEL_NAME = "distilbert-base-uncased"
TRAIN_PATH = "data/processed/train.jsonl"


def main():
    tok = AutoTokenizer.from_pretrained(MODEL_NAME)
    records = load_jsonl(TRAIN_PATH)
    titles = [r["title"] or "" for r in records]
    bodies = [(r["body"] or "")[:MAX_BODY_CHARS] for r in records]
    enc = tok(titles, bodies, truncation=False, verbose=False)
    lengths = np.array([len(x) for x in enc["input_ids"]])
    labels = np.array([r["label"] for r in records])

    print("issues:", len(lengths))
    for p in (50, 75, 90, 95, 99):
        print(f"p{p}: {np.percentile(lengths, p):.0f} tokens")
    print("max:", lengths.max())
    for cap in (128, 192, 256, 384, 512):
        print(f"longer than {cap}: {(lengths > cap).mean() * 100:.1f}%")
    for name in LABELS:
        sub = lengths[labels == name]
        print(f"{name}: median {np.median(sub):.0f}, p95 {np.percentile(sub, 95):.0f}")


if __name__ == "__main__":
    main()
