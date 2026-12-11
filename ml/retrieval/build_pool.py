"""Merges labeled issues, *duplicate issues and fetched originals into one retrieval pool, pool.jsonl, sorted by (created_at, number).
Raises if any issue postdates the data cutoff; a row-count assertion catches rows lost or invented in the merge.
"""

import json
from collections import Counter
from pathlib import Path

from ml.data.split_dataset import PROCESSED, read_rows, write_rows

LABELED = PROCESSED / "issues_labeled.jsonl"
DUPLICATE_PAGES = Path("data/raw") / "microsoft__vscode" / "star-duplicate"
ORIGINALS_FILE = Path("data/raw") / "microsoft__vscode" / "duplicate-originals" / "originals.jsonl"
OUT_FILE = PROCESSED / "pool.jsonl"

CUTOFF = "2026-10-21T04:32:34Z"


def load_duplicate_items(page_files):
    items = []
    for page_file in page_files:
        saved = json.loads(page_file.read_text(encoding="utf-8"))
        items.extend(saved["items"])
    return items


def load_original_rows(path):
    if not path.exists():
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                record = json.loads(line)
                if record.get("status") == "ok":
                    rows.append(record)
    return rows


def _row(source, in_labeled, extra_original=False):
    return {
        "number": source["number"],
        "title": source["title"] or "",
        "body": source["body"] or "",
        "created_at": source["created_at"],
        "state": source["state"],
        "in_labeled": in_labeled,
        "is_duplicate": False,
        "extra_original": extra_original,
    }


def merge_pool(labeled_rows, duplicate_items, original_rows=()):
    stats = Counter()
    pool = {}

    for source in labeled_rows:
        pool[source["number"]] = _row(source, in_labeled=True)
        stats["labeled_rows"] += 1

    seen = set()
    for item in duplicate_items:
        stats["duplicate_items_read"] += 1
        if "pull_request" in item:
            stats["dropped_pull_request"] += 1
            continue
        number = item["number"]
        if number in seen:
            stats["repeat_in_duplicate_pages"] += 1
            continue
        seen.add(number)
        stats["duplicate_issues"] += 1

        if number in pool:
            stats["in_both"] += 1
            existing = pool[number]
            if existing["title"] != (item["title"] or "") or existing["body"] != (item["body"] or ""):
                stats["text_differs"] += 1
        else:
            pool[number] = _row(item, in_labeled=False)
            stats["only_duplicate"] += 1
        pool[number]["is_duplicate"] = True

    for source in original_rows:
        stats["original_rows_read"] += 1
        if source["number"] in pool:
            stats["original_already_in_pool"] += 1
            continue
        pool[source["number"]] = _row(source, in_labeled=False, extra_original=True)
        stats["original_added"] += 1

    rows = sorted(pool.values(), key=lambda r: (r["created_at"], r["number"]))
    return rows, stats


def check_cutoff(rows):
    newest = max(r["created_at"] for r in rows)
    if newest > CUTOFF:
        raise ValueError(f"pool has an issue created at {newest}, after the cutoff {CUTOFF}")
    return newest


def main():
    if not LABELED.exists():
        raise SystemExit(f"{LABELED} not found. Run ml.data.build_dataset first.")
    page_files = sorted(DUPLICATE_PAGES.glob("page_*.json"))
    if not page_files:
        raise SystemExit(f"no pages in {DUPLICATE_PAGES}. Run ml/retrieval/download_duplicates.py first.")

    original_rows = load_original_rows(ORIGINALS_FILE)
    if not original_rows:
        print(f"note: no usable originals in {ORIGINALS_FILE}; pool built without them")

    rows, stats = merge_pool(read_rows(LABELED), load_duplicate_items(page_files), original_rows)

    expected = stats["labeled_rows"] + stats["only_duplicate"] + stats["original_added"]
    assert len(rows) == expected, "rows were lost or invented"
    newest = check_cutoff(rows)
    write_rows(OUT_FILE, rows)

    for key in (
        "labeled_rows",
        "duplicate_items_read",
        "dropped_pull_request",
        "repeat_in_duplicate_pages",
        "duplicate_issues",
        "in_both",
        "text_differs",
        "only_duplicate",
        "original_rows_read",
        "original_already_in_pool",
        "original_added",
    ):
        print(f"{key:<28}{stats[key]:>8,}")
    print(f"{'pool total':<28}{len(rows):>8,}")
    print(f"{'flagged as duplicate':<28}{sum(r['is_duplicate'] for r in rows):>8,}")
    print(f"{'empty body':<28}{sum(1 for r in rows if not r['body'].strip()):>8,}")
    print(f"oldest: {rows[0]['created_at']}   newest: {newest}")
    print("saved:", OUT_FILE)


if __name__ == "__main__":
    main()
