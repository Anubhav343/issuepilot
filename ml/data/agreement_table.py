"""Compares the issue form's declared Type line with the triage label and prints agreement tables.
Reads issues_labeled.jsonl; declared types that map to no class are counted as "other".
"""

import json
from collections import Counter
from pathlib import Path

from ml.data.text import extract_declared_type

IN_FILE = Path("data/processed/issues_labeled.jsonl")
classes = ("bug", "feature", "question")
DECLARED_TO_CLASS = {
    "bug": "bug",
    "feature request": "feature",
    "question": "question",
}

with IN_FILE.open(encoding="utf-8") as f:
    records = [json.loads(line) for line in f]

total = Counter()
has_declared = Counter()
has_feature_template = Counter()
starts_testing = Counter()
declared_values = Counter()
crosstab = Counter()

for record in records:
    label = record["label"]
    body = record["body"]
    total[label] += 1

    declared = extract_declared_type(body)
    if declared is not None:
        has_declared[label] += 1
        declared_values[declared] += 1
        declared_class = DECLARED_TO_CLASS.get(declared, "other")
        crosstab[(declared_class, label)] += 1

    if "feature_request_template" in body:
        has_feature_template[label] += 1
    if body.lstrip().startswith("Testing #"):
        starts_testing[label] += 1


def share(counter, label):
    return f"{counter[label] / total[label]:.1%}"


print("Per class: share of rows carrying each signal")
print(f"{'class':<10}{'rows':>8}{'declared':>10}{'feat_tmpl':>11}{'Testing #':>11}")
for label in classes:
    print(
        f"{label:<10}{total[label]:>8}{share(has_declared, label):>10}"
        f"{share(has_feature_template, label):>11}{share(starts_testing, label):>11}"
    )

print("\nMost common declared types (all values, before mapping):")
for value, count in declared_values.most_common(8):
    print(f"  {value:<28}{count:>8}")

print("\nDeclared type (rows) against triage label (columns):")
print(f"{'declared':<10}" + "".join(f"{label:>10}" for label in classes) + f"{'agree':>10}")
for declared_class in list(classes) + ["other"]:
    row_total = sum(crosstab[(declared_class, label)] for label in classes)
    cells = "".join(f"{crosstab[(declared_class, label)]:>10}" for label in classes)
    if declared_class == "other" or row_total == 0:
        agree = "-"
    else:
        agree = f"{crosstab[(declared_class, declared_class)] / row_total:.1%}"
    print(f"{declared_class:<10}{cells}{agree:>10}")

mappable = sum(
    crosstab[(declared_class, label)]
    for declared_class in classes
    for label in classes
)
matched = sum(crosstab[(name, name)] for name in classes)

if mappable:
    print(
        f"\nOverall agreement on rows whose declared type maps to a class: "
        f"{matched} of {mappable} ({matched / mappable:.1%})"
    )
