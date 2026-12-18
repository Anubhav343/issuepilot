"""Builds the gate's fixture and floor: a seeded, class-balanced sample of the validation split, scored once by Model A.
Reads only val.jsonl, never test, and refuses to overwrite an existing fixture or floor.
"""

import argparse
import json
import random
from collections import defaultdict

from ml.data.split_dataset import PROCESSED, write_rows
from ml.eval.gate import DATA, FIXTURE, FLOOR, macro_f1, read_fixture, rows_sha256
from ml.eval.metrics import LABELS

NAME = "issuepilot-labeler"
BASELINE_ALIAS = "baseline"
TRACKING_URI = "sqlite:///mlflow.db"
KEPT_FIELDS = ("number", "title", "body", "label")


def sample_per_class(rows, per_class, seed):
    by_label = defaultdict(list)
    for row in rows:
        by_label[row["label"]].append(row)

    rng = random.Random(seed)
    chosen = []
    for label in LABELS:
        pool = sorted(by_label[label], key=lambda r: r["number"])  
        if len(pool) < per_class:
            raise ValueError(f"only {len(pool)} {label} issues, need {per_class}")
        chosen.extend(rng.sample(pool, per_class))
    return sorted(chosen, key=lambda r: (r["created_at"], r["number"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-class", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    existing = [p for p in (FIXTURE, FLOOR) if p.exists()]
    if existing:
        print("Gate files already exist, not overwriting:", *existing, sep="\n  ")
        return

    import mlflow
    import mlflow.pyfunc

    from ml.data.split_dataset import read_rows

    sample = sample_per_class(read_rows(PROCESSED / "val.jsonl"), args.per_class, args.seed)
    DATA.mkdir(exist_ok=True)
    write_rows(FIXTURE, [{field: row[field] for field in KEPT_FIELDS} for row in sample])
    rows = read_fixture()

    mlflow.set_tracking_uri(TRACKING_URI)
    version = mlflow.MlflowClient().get_model_version_by_alias(NAME, BASELINE_ALIAS).version
    score = macro_f1(mlflow.pyfunc.load_model(f"models:/{NAME}@{BASELINE_ALIAS}"), rows)

    floor = {
        "baseline": f"{NAME}@{BASELINE_ALIAS} version {version}",
        "floor_macro_f1": score,
        "fixture_sha256": rows_sha256(rows),
        "rows": len(rows),
        "per_class": args.per_class,
        "seed": args.seed,
        "source": "validation split",
    }
    FLOOR.write_text(json.dumps(floor, indent=2) + "\n")
    print(f"fixture: {len(rows)} validation issues, {FIXTURE.stat().st_size / 1000:.0f} KB")
    print(f"floor: Model A macro-F1 {score:.4f} on the fixture ({floor['baseline']})")


if __name__ == "__main__":
    main()
