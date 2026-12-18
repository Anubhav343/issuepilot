"""Model-quality gate: scores the exported champion on the committed fixture and fails if its macro-F1 is below Model A's recorded floor.
The fixture comes from the validation split and its hash is recorded with the floor, so the two cannot drift apart unnoticed.
"""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import f1_score

from ml.eval.metrics import LABELS

DATA = Path(__file__).parent / "gate_data"
FIXTURE = DATA / "fixture.jsonl"
FLOOR = DATA / "floor.json"
MODEL_DIR = Path("models/labeler")
TOLERANCE = 1e-9  # float noise only: the gate must not forgive a real drop


def read_fixture(path=None):
    rows = []
    with open(path or FIXTURE, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def rows_sha256(rows):
    text = json.dumps(rows, sort_keys=True, ensure_ascii=False)  
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def macro_f1(model, rows):
    frame = pd.DataFrame({"title": [r["title"] for r in rows], "body": [r["body"] for r in rows]})
    probs = model.predict(frame)[LABELS].to_numpy()
    predicted = [LABELS[i] for i in probs.argmax(axis=1)]
    return float(f1_score([r["label"] for r in rows], predicted, labels=LABELS, average="macro", zero_division=0))


def passes(score, floor):
    return score >= floor - TOLERANCE


def main():
    import mlflow.pyfunc

    floor = json.loads(FLOOR.read_text())
    rows = read_fixture()
    if rows_sha256(rows) != floor["fixture_sha256"]:
        print("The fixture does not match the hash recorded with the floor. Rebuild both together.")
        return 1

    champion = json.loads((MODEL_DIR / "registry.json").read_text())
    score = macro_f1(mlflow.pyfunc.load_model(str(MODEL_DIR)), rows)
    print(f"champion {champion['name']} version {champion['version']}: macro-F1 {score:.4f} on {len(rows)} validation issues")
    print(f"floor, {floor['baseline']}: {floor['floor_macro_f1']:.4f}")
    if not passes(score, floor["floor_macro_f1"]):
        print("FAIL: the champion is below Model A on the fixture")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
