"""Scores retrieval on duplicate queries: embeddings and dup_queries.jsonl in, recall at 1/5/20/50 per split out.
Only older issues are candidates; the test split is refused unless --final is passed.
"""

import argparse
import json
import time

import numpy as np

from ml.data.split_dataset import PROCESSED, read_rows
from ml.retrieval.embed import OUT_ROOT, load_embeddings

POOL_FILE = PROCESSED / "pool.jsonl"
QUERIES_FILE = PROCESSED / "dup_queries.jsonl"
RUNS = ("minilm", "minilm-stripped", "bge", "bge-stripped")
KS = (1, 5, 20, 50)
TOP_K = 50


def check_alignment(numbers, pool_numbers):
    if list(numbers) != list(pool_numbers):
        raise ValueError(
            f"embeddings cover {len(numbers):,} issues but pool.jsonl has {len(pool_numbers):,} "
            "(or a different order): rerun python -m ml.retrieval.embed for this setup"
        )


def topk_older(vectors, query_rows, k, batch_size=256):
    n = len(vectors)
    top_rows = np.full((len(query_rows), k), -1, dtype=np.int64)
    top_scores = np.full((len(query_rows), k), -np.inf, dtype=np.float32)
    columns = np.arange(n)[None, :]
    for start in range(0, len(query_rows), batch_size):
        rows = np.asarray(query_rows[start:start + batch_size])
        scores = vectors[rows] @ vectors.T
        scores[columns >= rows[:, None]] = -np.inf  # the pool is time-sorted, so a larger row index means a newer issue
        width = min(k, n)
        part = np.argpartition(-scores, width - 1, axis=1)[:, :width]
        part_scores = np.take_along_axis(scores, part, axis=1)
        order = np.argsort(-part_scores, axis=1)
        part = np.take_along_axis(part, order, axis=1)
        part_scores = np.take_along_axis(part_scores, order, axis=1)
        part[np.isneginf(part_scores)] = -1
        top_rows[start:start + len(rows), :width] = part
        top_scores[start:start + len(rows), :width] = part_scores
    return top_rows, top_scores


def first_correct_rank(top_numbers, answers):
    answers = set(answers)
    for position, number in enumerate(top_numbers, start=1):
        if number in answers:
            return position
    return 0


def recall_at(ranks, ks=KS):
    ranks = np.asarray(ranks)
    return {k: float(np.mean((ranks > 0) & (ranks <= k))) for k in ks}


def per_cluster_recall(ranks, cluster_keys, ks=KS):
    ranks = np.asarray(ranks)
    keys = np.asarray(cluster_keys)
    result = {}
    for k in ks:
        hits = (ranks > 0) & (ranks <= k)
        result[k] = float(np.mean([hits[keys == key].mean() for key in np.unique(keys)]))
    return result


def evaluate_queries(top_numbers, queries, ks=KS):
    cluster_ranks = [first_correct_rank(top_numbers[i], q["answers"]) for i, q in enumerate(queries)]
    strict_ranks = [first_correct_rank(top_numbers[i], q["strict_answers"]) for i, q in enumerate(queries)]
    cluster_keys = [q["answers"][0] for q in queries]
    return {
        "queries": len(queries),
        "cluster": recall_at(cluster_ranks, ks),
        "strict": recall_at(strict_ranks, ks),
        "per_cluster": per_cluster_recall(cluster_ranks, cluster_keys, ks),
    }


def format_line(run, split, result):
    def block(name):
        return " ".join(f"{100 * result[name][k]:5.1f}" for k in KS)

    return f"{run:<16}{split:<7}{result['queries']:>7,} | {block('cluster')} | {block('strict')} | {block('per_cluster')}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", choices=RUNS + ("all",), required=True)
    parser.add_argument("--splits", nargs="+", choices=("train", "val", "test"), default=["val"])
    parser.add_argument("--final", action="store_true", help="required to score the test split")
    args = parser.parse_args()

    if "test" in args.splits and not args.final:
        raise SystemExit("the test split is scored once, at the very end: add --final if that is now")

    pool_numbers = [row["number"] for row in read_rows(POOL_FILE)]
    row_of = {number: i for i, number in enumerate(pool_numbers)}
    all_queries = read_rows(QUERIES_FILE)

    print(f"{'':<23}{'':>7}   {'cluster R@1/5/20/50':<23}   {'strict R@1/5/20/50':<23}   per-cluster R@1/5/20/50")
    for run in (RUNS if args.run == "all" else (args.run,)):
        vectors, numbers, meta = load_embeddings(OUT_ROOT / run)
        check_alignment(numbers.tolist(), pool_numbers)
        for split in args.splits:
            queries = [q for q in all_queries if q["split"] == split]
            query_rows = [row_of[q["query"]] for q in queries]
            started = time.time()
            top_rows, top_scores = topk_older(vectors, query_rows, TOP_K)
            top_numbers = np.where(top_rows >= 0, numbers[np.clip(top_rows, 0, None)], -1)
            result = evaluate_queries(top_numbers, queries)
            print(format_line(run, split, result) + f"   ({time.time() - started:.0f}s)")
            np.savez(
                OUT_ROOT / run / f"topk_{split}.npz",
                query_numbers=np.array([q["query"] for q in queries]),
                top_numbers=top_numbers,
                top_scores=top_scores,
            )
            (OUT_ROOT / run / f"eval_{split}.json").write_text(
                json.dumps({"run": run, "split": split, **result}, indent=2), encoding="utf-8"
            )


if __name__ == "__main__":
    main()
