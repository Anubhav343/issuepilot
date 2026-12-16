"""Turns the raw GitHub pages into issues_labeled.jsonl: one row per issue with a single class label.
Drops repeats, pull requests and mixed-class issues, and asserts every input row is kept or counted as dropped.
"""

import json
from collections import Counter
from pathlib import Path

from ml.data.labels import LABEL_MAP, map_labels

RAW_DIR = Path("data/raw") / "microsoft__vscode"
OUT_FILE = Path("data/processed/issues_labeled.jsonl")

stats = Counter()
seen = set()
records = []

for page_file in sorted(RAW_DIR.glob("*/page_*.json")):
    saved = json.loads(page_file.read_text(encoding="utf-8"))
    for item in saved["items"]:
        stats["rows_read"] += 1
        number = item["number"]

        if number in seen:
            stats["dropped_repeat"] += 1
            continue
        seen.add(number)

        if "pull_request" in item:  # GitHub's issues endpoint also returns pull requests
            stats["dropped_pull_request"] += 1
            continue

        label_names = [label["name"] for label in item["labels"]]
        issue_class = map_labels(label_names, LABEL_MAP)
        if issue_class is None:
            stats["dropped_mixed_classes"] += 1
            continue

        records.append({
            "number": number,
            "title": item["title"],
            "body": item["body"] or "",
            "label": issue_class,
            "source_labels": "|".join(sorted(n for n in label_names if n in LABEL_MAP)),
            "state": item["state"],
            "created_at": item["created_at"],
            "closed_at": item["closed_at"],
        })
        stats["kept_" + issue_class] += 1

OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
with OUT_FILE.open("w", encoding="utf-8") as f:
    for record in records:
        f.write(json.dumps(record) + "\n")

classes = ("bug", "feature", "question")
kept_total = sum(stats["kept_" + name] for name in classes)
accounted = kept_total + stats["dropped_repeat"] + stats["dropped_pull_request"] + stats["dropped_mixed_classes"]
assert accounted == stats["rows_read"], "every row must be kept or counted as dropped"

for key, value in sorted(stats.items()):
    print(f"{key:<26}{value:>8}")
for name in classes:
    count = stats["kept_" + name]
    print(f"{name:<10}{count:>8}  {count / kept_total:.1%}")
print("saved:", OUT_FILE)
