"""Chooses the duplicate-flag threshold: top-1 scores of duplicate queries and non-duplicates in, precision/recall table and plot out.
Thresholds are picked on val only; test is scored once, with a threshold fixed beforehand and --final.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from ml.data.split_dataset import SOURCE, read_rows
from ml.retrieval.embed import OUT_ROOT, load_embeddings
from ml.retrieval.evaluate import POOL_FILE, QUERIES_FILE, RUNS, check_alignment, topk_older
from ml.retrieval.guards import apply_vetoes, count_vetoes, veto_reasons
from ml.retrieval.pairs import assign_split, split_starts

TARGETS = (0.90, 0.95, 0.98)
MIN_PREDICTIONS = 30
FIXED = (0.90, 0.93, 0.95, 0.97, 0.99)
REPORT_DIR = Path("reports")


def negative_rows(pool_rows, cluster_numbers, split, val_start, test_start):
    chosen = []
    for i, row in enumerate(pool_rows):
        if row["is_duplicate"] or row["number"] in cluster_numbers:
            continue
        key = (row["created_at"], row["number"])
        if assign_split(key, val_start, test_start) == split:
            chosen.append(i)
    return chosen


def top1(vectors, numbers, rows):
    top_rows, top_scores = topk_older(vectors, rows, 1)
    found = top_rows[:, 0]
    return np.where(found >= 0, numbers[np.clip(found, 0, None)], -1), top_scores[:, 0]


def score_items(run, split):
    pool_rows = read_rows(POOL_FILE)
    pool_numbers = [row["number"] for row in pool_rows]
    row_of = {number: i for i, number in enumerate(pool_numbers)}
    vectors, numbers, _ = load_embeddings(OUT_ROOT / run)
    check_alignment(numbers.tolist(), pool_numbers)

    all_queries = read_rows(QUERIES_FILE)
    cluster_numbers = set()
    for q in all_queries:
        cluster_numbers.add(q["query"])
        cluster_numbers.update(q["answers"])
    val_start, test_start = split_starts(read_rows(SOURCE))

    queries = [q for q in all_queries if q["split"] == split]
    positive_rows = [row_of[q["query"]] for q in queries]
    negatives = negative_rows(pool_rows, cluster_numbers, split, val_start, test_start)

    positive_found, positive_scores = top1(vectors, numbers, positive_rows)
    positive_correct = np.array([positive_found[i] in set(q["answers"]) for i, q in enumerate(queries)])
    negative_found, negative_scores = top1(vectors, numbers, negatives)
    positive_veto = veto_reasons(pool_rows, row_of, positive_rows, positive_found)
    negative_veto = veto_reasons(pool_rows, row_of, negatives, negative_found)
    return {
        "pool_rows": pool_rows,
        "row_of": row_of,
        "queries": queries,
        "positive_rows": positive_rows,
        "positive_found": positive_found,
        "positive_scores": positive_scores,
        "positive_correct": positive_correct,
        "negatives": negatives,
        "negative_found": negative_found,
        "negative_scores": negative_scores,
        "positive_veto": positive_veto,
        "negative_veto": negative_veto,
    }


def pr_points(scores, correct, n_positives):
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    true_positives = np.cumsum(correct[order].astype(np.int64))
    predicted = np.arange(1, len(sorted_scores) + 1)
    last_of_each_score = np.append(sorted_scores[1:] != sorted_scores[:-1], True)  # tied scores must be flagged together
    return (
        sorted_scores[last_of_each_score],
        true_positives[last_of_each_score] / predicted[last_of_each_score],
        true_positives[last_of_each_score] / n_positives,
        predicted[last_of_each_score],
    )


def choose_threshold(thresholds, precision, recall, predicted, target, min_predictions=MIN_PREDICTIONS):
    allowed = np.flatnonzero((precision >= target) & (predicted >= min_predictions))
    if len(allowed) == 0:
        return None
    return int(allowed[-1])


def metrics_at(scores, correct, n_positives, threshold):
    flagged = scores >= threshold
    predictions = int(flagged.sum())
    true_positives = int((correct & flagged).sum())
    return {
        "threshold": float(threshold),
        "predictions": predictions,
        "true_positives": true_positives,
        "precision": true_positives / predictions if predictions else float("nan"),
        "recall": true_positives / n_positives,
    }


def save_plot(path, precision, recall, chosen):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: skipped the plot")
        return
    fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
    ax.plot(recall, precision, color="#2563eb", linewidth=2)
    for label, point in chosen.items():
        ax.plot(point["recall"], point["precision"], "o", color="#111827", markersize=8)
        ax.annotate(label, (point["recall"], point["precision"]), textcoords="offset points", xytext=(6, -12), fontsize=9)
    ax.set_xlabel("recall (duplicates correctly flagged)")
    ax.set_ylabel("precision (flags that are right)")
    ax.set_ylim(0, 1.02)
    ax.set_xlim(0, max(0.01, float(np.max(recall)) * 1.05))
    ax.set_title("Duplicate flag: precision against recall")
    ax.grid(color="#e5e7eb", linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", choices=RUNS, default="bge-stripped")
    parser.add_argument("--split", choices=("val", "test"), default="val")
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--no-guards", action="store_true")
    args = parser.parse_args()

    if args.split == "test" and not (args.final and args.threshold is not None):
        raise SystemExit("test is scored once, at the very end: use --final and a --threshold chosen on val")

    items = score_items(args.run, args.split)
    queries = items["queries"]
    negatives = items["negatives"]
    positive_scores = items["positive_scores"]
    positive_correct = items["positive_correct"]
    negative_scores = items["negative_scores"]

    if args.no_guards:
        scores = np.concatenate([positive_scores, negative_scores])
    else:
        scores = np.concatenate([
            apply_vetoes(positive_scores, items["positive_veto"]),
            apply_vetoes(negative_scores, items["negative_veto"]),
        ])
    correct = np.concatenate([positive_correct, np.zeros(len(negative_scores), dtype=bool)])
    n_positives = len(queries)
    print(f"{args.run} on {args.split}: {n_positives:,} duplicate queries, {len(negatives):,} non-duplicate issues")
    print(f"top-1 is correct for {positive_correct.mean():.1%} of the duplicate queries")
    print(f"median top-1 score: duplicates {np.median(positive_scores):.3f}, non-duplicates {np.median(negative_scores):.3f}")
    if args.no_guards:
        print("guards off")
    else:
        print("guards on; vetoed among top-1 scores >= 0.90:")
        print(f"  duplicate queries: {dict(count_vetoes(positive_scores, items['positive_veto'], 0.90))}")
        print(f"  non-duplicates:    {dict(count_vetoes(negative_scores, items['negative_veto'], 0.90))}")

    if args.threshold is not None:
        result = metrics_at(scores, correct, n_positives, args.threshold)
        print(f"\nat threshold {args.threshold:.3f}: {result['predictions']:,} flags, "
              f"precision {result['precision']:.1%}, recall {result['recall']:.1%}")
        return

    thresholds, precision, recall, predicted = pr_points(scores, correct, n_positives)
    print(f"\n{'threshold':<11}{'flags':>8}{'precision':>11}{'recall':>9}")
    for fixed in FIXED:
        result = metrics_at(scores, correct, n_positives, fixed)
        print(f"{fixed:<11.2f}{result['predictions']:>8,}{result['precision']:>11.1%}{result['recall']:>9.1%}")
    chosen = {}
    print(f"\n{'target precision':<18}{'threshold':>10}{'flags':>8}{'precision':>11}{'recall':>9}")
    for target in TARGETS:
        index = choose_threshold(thresholds, precision, recall, predicted, target)
        if index is None:
            print(f"{target:<18.0%} not reachable with at least {MIN_PREDICTIONS} flags")
            continue
        result = metrics_at(scores, correct, n_positives, thresholds[index])
        chosen[f"{target:.0%}"] = result
        print(f"{target:<18.0%}{result['threshold']:>10.3f}{result['predictions']:>8,}"
              f"{result['precision']:>11.1%}{result['recall']:>9.1%}")

    suffix = "_noguards" if args.no_guards else ""
    json_path = OUT_ROOT / args.run / f"thresholds_val{suffix}.json"
    json_path.write_text(json.dumps(chosen, indent=2), encoding="utf-8")
    plot_path = REPORT_DIR / f"retrieval_pr_{args.run}_{args.split}{suffix}.png"
    save_plot(plot_path, precision, recall, chosen)
    print("saved:", json_path, "and", plot_path)


if __name__ == "__main__":
    main()
