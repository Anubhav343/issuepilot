"""Scores a majority-class baseline on the validation split: train labels in, macro-F1 report out.
The majority label comes from train only, so val never influences the baseline.
"""

from collections import Counter

from ml.data.split_dataset import PROCESSED, read_rows
from ml.eval.metrics import evaluate


def main():
    train = read_rows(PROCESSED / "train.jsonl")
    val = read_rows(PROCESSED / "val.jsonl")

    majority = Counter(r["label"] for r in train).most_common(1)[0][0]
    print("majority label in train:", majority)

    y_true = [r["label"] for r in val]
    y_pred = [majority] * len(val)
    evaluate(y_true, y_pred, name=f"dummy: always '{majority}' (val)")


if __name__ == "__main__":
    main()
