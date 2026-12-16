"""Samples flagged duplicate pairs per score band from val and writes data/audit_sample.txt to judge by hand.
Val only; the sample is seeded, so a rerun picks the same pairs.
"""

import argparse
import random
from pathlib import Path

from ml.data.text import embedding_text
from ml.retrieval.evaluate import RUNS
from ml.retrieval.false_flags import normalize_title
from ml.retrieval.threshold import score_items

OUT_FILE = Path("data/audit_sample.txt")
BANDS = ((0.90, 0.95), (0.95, 0.98), (0.98, 0.99), (0.99, float("inf")))
PER_BAND = 25
SNIPPET = 300
SEED = 7


def band_index(score):
    for i, (low, high) in enumerate(BANDS):
        if low <= score < high:
            return i
    return None


def band_label(index):
    low, high = BANDS[index]
    return f">= {low:.2f}" if high == float("inf") else f"{low:.2f} to {high:.2f}"


def sample_per_band(items, per_band=PER_BAND, seed=SEED):
    rng = random.Random(seed)
    by_band = {i: [] for i in range(len(BANDS))}
    for item in items:
        index = band_index(item["score"])
        if index is not None:
            by_band[index].append(item)
    chosen = {}
    for index, members in by_band.items():
        members = sorted(members, key=lambda m: m["query"])  # a fixed order makes the seeded sample reproducible
        chosen[index] = (len(members), rng.sample(members, min(per_band, len(members))))
    return chosen


def snippet(row):
    text = embedding_text(row["title"], row["body"], strip_template=True)
    title = " ".join((row["title"] or "").split())
    rest = text[len(title):].strip() if text.startswith(title) else text
    return rest[:SNIPPET] if rest else "(no body)"


def collect(items):
    pool_rows, row_of = items["pool_rows"], items["row_of"]
    found = []

    def add(kind, rows, matches, scores, correct=None):
        for i, row in enumerate(rows):
            if matches[i] < 0:
                continue
            kind_i = kind if correct is None else ("labeled-correct" if correct[i] else "labeled-wrong")
            found.append({
                "kind": kind_i,
                "score": float(scores[i]),
                "query": pool_rows[row]["number"],
                "query_row": row,
                "match": int(matches[i]),
            })

    add("not-labeled", items["negatives"], items["negative_found"], items["negative_scores"])
    add("positive", items["positive_rows"], items["positive_found"], items["positive_scores"], items["positive_correct"])
    return found


def format_entry(number, item, pool_rows, row_of):
    query = pool_rows[item["query_row"]]
    match = pool_rows[row_of[item["match"]]]
    same_title = normalize_title(query["title"]) == normalize_title(match["title"])
    lines = [
        f"[{number}] score {item['score']:.4f} | label status: {item['kind']} | same title: {'yes' if same_title else 'no'}",
        f"  NEW   #{query['number']} {query['created_at'][:10]} | {query['title']}",
        f"        {snippet(query)}",
        f"  MATCH #{match['number']} {match['created_at'][:10]} | {match['title']}",
        f"        {snippet(match)}",
        "  verdict: ",
        "",
    ]
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", choices=RUNS, default="bge-stripped")
    args = parser.parse_args()

    items = score_items(args.run, "val")
    pool_rows, row_of = items["pool_rows"], items["row_of"]
    chosen = sample_per_band(collect(items))

    lines = [
        "AUDIT SAMPLE: judge each pair. Verdict: DUP (same problem or request), RELATED (same area, not the same), DIFFERENT, JUNK (no information).",
        "",
    ]
    number = 1
    print(f"{'band':<14}{'flags':>8}{'sampled':>9}{'labeled-correct':>17}{'same title':>12}")
    for index, (total, sample) in chosen.items():
        lines += ["=" * 70, f"BAND {band_label(index)}   ({total:,} flags in val, {len(sample)} shown)", "=" * 70, ""]
        correct = sum(s["kind"] == "labeled-correct" for s in sample)
        same = sum(
            normalize_title(pool_rows[s["query_row"]]["title"]) == normalize_title(pool_rows[row_of[s["match"]]]["title"])
            for s in sample
        )
        print(f"{band_label(index):<14}{total:>8,}{len(sample):>9}{correct:>17}{same:>12}")
        for item in sample:
            lines += format_entry(number, item, pool_rows, row_of)
            number += 1

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print("saved:", OUT_FILE)


if __name__ == "__main__":
    main()
