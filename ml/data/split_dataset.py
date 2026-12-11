"""Splits issues_labeled.jsonl by creation time into train, val and test (70/15/15) and writes three files.
The split is fixed once: it refuses to overwrite existing files, and asserts no time overlap between splits.
"""

import json
from collections import Counter
from pathlib import Path

PROCESSED = Path("data/processed")
SOURCE = PROCESSED / "issues_labeled.jsonl"

TRAIN_FRAC = 0.70
VAL_FRAC = 0.15


def read_rows(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def write_rows(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def split_by_time(rows):
    ordered = sorted(rows, key=lambda r: (r["created_at"], r["number"]))  # number breaks same-second ties

    n = len(ordered)
    n_train = int(n * TRAIN_FRAC)
    n_val = int(n * VAL_FRAC)

    train = ordered[:n_train]
    val = ordered[n_train:n_train + n_val]
    test = ordered[n_train + n_val:]
    return train, val, test


def summarize(name, rows):
    labels = Counter(r["label"] for r in rows)
    print(f"\n{name}: {len(rows):,} rows")
    print(f"  oldest created_at: {rows[0]['created_at']}")
    print(f"  newest created_at: {rows[-1]['created_at']}")
    for label, count in sorted(labels.items()):
        print(f"  {label:<10} {count:>7,}  ({count / len(rows):.1%})")


def main():
    outputs = {name: PROCESSED / f"{name}.jsonl" for name in ("train", "val", "test")}

    existing = [p for p in outputs.values() if p.exists()]
    if existing:
        print("Split files already exist, not overwriting:", *existing, sep="\n  ")
        return

    rows = read_rows(SOURCE)
    train, val, test = split_by_time(rows)

    assert len(train) + len(val) + len(test) == len(rows), "rows were lost or duplicated"
    assert train[-1]["created_at"] <= val[0]["created_at"], "train overlaps val in time"
    assert val[-1]["created_at"] <= test[0]["created_at"], "val overlaps test in time"

    if train[-1]["created_at"] == val[0]["created_at"]:
        print("note: train/val boundary falls inside one timestamp")
    if val[-1]["created_at"] == test[0]["created_at"]:
        print("note: val/test boundary falls inside one timestamp")

    for name, split in (("train", train), ("val", val), ("test", test)):
        write_rows(outputs[name], split)
        summarize(name, split)

    print(f"\nTotal: {len(rows):,} rows -> files written to {PROCESSED}")


if __name__ == "__main__":
    main()
