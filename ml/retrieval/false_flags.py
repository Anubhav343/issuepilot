"""Lists the highest-scoring wrong duplicate flags on val into data/false_flags.txt, to read by hand.
Covers non-duplicates that got a match and duplicates whose top-1 is wrong; val only.
"""

import argparse
from pathlib import Path

import numpy as np

from ml.retrieval.evaluate import RUNS
from ml.retrieval.threshold import score_items

OUT_FILE = Path("data/false_flags.txt")
SHOWN = 40
MIN_SCORE = 0.95


def normalize_title(title):
    return " ".join((title or "").lower().split())


def looks_like_test_item(title):
    return normalize_title(title).startswith("testing #")


def describe(pool_rows, query_row, match_number, row_of, score):
    query = pool_rows[query_row]
    match = pool_rows[row_of[match_number]]
    return {
        "score": float(score),
        "query": query["number"],
        "query_date": query["created_at"][:10],
        "query_title": query["title"],
        "query_body_empty": not query["body"].strip(),
        "match": match["number"],
        "match_title": match["title"],
    }


def summarize(rows):
    if not rows:
        return "none"
    same = sum(normalize_title(r["query_title"]) == normalize_title(r["match_title"]) for r in rows)
    testing = sum(looks_like_test_item(r["query_title"]) or looks_like_test_item(r["match_title"]) for r in rows)
    empty = sum(r["query_body_empty"] for r in rows)
    return (f"{len(rows):,} flags; same title as the match: {same:,} ({same / len(rows):.0%}); "
            f"a 'Testing #' title: {testing:,} ({testing / len(rows):.0%}); empty body: {empty:,} ({empty / len(rows):.0%})")


def format_rows(rows):
    lines = []
    for r in rows:
        lines.append(f"#{r['query']} {r['query_date']} | {r['query_title']}")
        lines.append(f"   -> #{r['match']} | {r['match_title']}   score {r['score']:.4f}")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", choices=RUNS, default="bge-stripped")
    args = parser.parse_args()

    items = score_items(args.run, "val")
    pool_rows, row_of = items["pool_rows"], items["row_of"]

    negatives = [
        describe(pool_rows, row, items["negative_found"][i], row_of, items["negative_scores"][i])
        for i, row in enumerate(items["negatives"])
        if items["negative_found"][i] >= 0
    ]
    wrong_positives = [
        describe(pool_rows, row, items["positive_found"][i], row_of, items["positive_scores"][i])
        for i, row in enumerate(items["positive_rows"])
        if not items["positive_correct"][i] and items["positive_found"][i] >= 0
    ]
    negatives.sort(key=lambda r: -r["score"])
    wrong_positives.sort(key=lambda r: -r["score"])

    high_negatives = [r for r in negatives if r["score"] >= MIN_SCORE]
    high_wrong = [r for r in wrong_positives if r["score"] >= MIN_SCORE]
    print(f"non-duplicate issues scoring >= {MIN_SCORE}: {summarize(high_negatives)}")
    print(f"duplicates whose top-1 is wrong, scoring >= {MIN_SCORE}: {summarize(high_wrong)}")
    print(f"non-duplicates with top-1 score >= 0.99: {sum(r['score'] >= 0.99 for r in negatives):,}")

    lines = [f"NON-DUPLICATE ISSUES with the highest top-1 score (top {SHOWN})", "=" * 70]
    lines += format_rows(negatives[:SHOWN])
    lines += ["", f"DUPLICATES whose top-1 is wrong, highest score first (top {SHOWN})", "=" * 70]
    lines += format_rows(wrong_positives[:SHOWN])
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print("saved:", OUT_FILE)


if __name__ == "__main__":
    main()
