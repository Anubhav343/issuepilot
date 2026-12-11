"""Re-runs the Phase 3 val retrieval evaluation through find_similar, exact and through the HNSW index, and compares both with NumPy.
Also counts duplicate flags at 0.95 that the index loses or adds; a one-off measurement for decision 0005, development database only.
"""

import argparse
import json
import random

import numpy as np
from sqlalchemy import select, text

from services.common.config import database_url
from services.common.db.load_embeddings import check_development_database
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.common.db.models import Issue, Repo
from services.common.db.similar import find_similar

TOP_K = 50
FLAG_AT = 0.95
KS = (1, 5, 20, 50)


def search(session, issue_id, exact):
    try:
        if exact:
            session.execute(text("SET LOCAL enable_indexscan = off"))  # forces the exact scan
        return find_similar(session, issue_id, limit=TOP_K)
    finally:
        session.rollback()


def search_all(session, issue_ids, exact, label):
    results = []
    for position, issue_id in enumerate(issue_ids, start=1):
        results.append(search(session, issue_id, exact))
        if position % 500 == 0:
            print(f"  {label}: {position:,} of {len(issue_ids):,}", flush=True)
    return results


def as_numbers(found):
    numbers = [item.number for item in found]
    return numbers + [-1] * (TOP_K - len(numbers))


def top_score(found):
    return found[0].similarity if found else float("-inf")


def format_metrics(name, result):
    cluster = " ".join(f"{100 * result['cluster'][k]:5.1f}" for k in KS)
    strict = " ".join(f"{100 * result['strict'][k]:5.1f}" for k in KS)
    return f"{name:<22}| {cluster} | {strict}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="bge-stripped")
    parser.add_argument("--full-name", default="microsoft/vscode")
    parser.add_argument("--negatives", type=int, default=2000, help="val non-duplicate issues to sample")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    from ml.data.split_dataset import SOURCE, read_rows
    from ml.retrieval.embed import OUT_ROOT
    from ml.retrieval.evaluate import POOL_FILE, QUERIES_FILE, evaluate_queries
    from ml.retrieval.pairs import split_starts
    from ml.retrieval.threshold import negative_rows

    url = database_url()
    check_development_database(url)
    engine = make_engine(url)

    queries = [q for q in read_rows(QUERIES_FILE) if q["split"] == "val"]
    pool_rows = read_rows(POOL_FILE)
    cluster_numbers = set()
    for q in read_rows(QUERIES_FILE):
        cluster_numbers.add(q["query"])
        cluster_numbers.update(q["answers"])
    val_start, test_start = split_starts(read_rows(SOURCE))
    negative_numbers = [
        pool_rows[i]["number"] for i in negative_rows(pool_rows, cluster_numbers, "val", val_start, test_start)
    ]
    negative_numbers = random.Random(args.seed).sample(negative_numbers, min(args.negatives, len(negative_numbers)))

    with make_session_factory(engine)() as session:
        repo_id = session.scalar(select(Repo.id).where(Repo.full_name == args.full_name))
        id_of = dict(session.execute(select(Issue.number, Issue.id).where(Issue.repo_id == repo_id)).all())

        missing = [q["query"] for q in queries if q["query"] not in id_of]
        missing += [n for n in negative_numbers if n not in id_of]
        if missing:
            raise SystemExit(f"{len(missing)} issues are not in the database, for example {missing[:3]}")

        positive_ids = [id_of[q["query"]] for q in queries]
        negative_ids = [id_of[n] for n in negative_numbers]
        print(f"{len(positive_ids):,} val duplicate queries, {len(negative_ids):,} sampled non-duplicates")

        exact_pos = search_all(session, positive_ids, True, "exact, duplicates")
        index_pos = search_all(session, positive_ids, False, "index, duplicates")
        exact_neg = search_all(session, negative_ids, True, "exact, non-duplicates")
        index_neg = search_all(session, negative_ids, False, "index, non-duplicates")
    engine.dispose()

    phase3 = json.loads((OUT_ROOT / args.run / "eval_val.json").read_text(encoding="utf-8"))
    phase3 = {part: {int(k): v for k, v in phase3[part].items()} for part in ("cluster", "strict")}

    sql_exact = evaluate_queries(np.array([as_numbers(f) for f in exact_pos]), queries)
    sql_index = evaluate_queries(np.array([as_numbers(f) for f in index_pos]), queries)

    print(f"\n{'':<22}| {'cluster R@1/5/20/50':<23} | strict R@1/5/20/50")
    print(format_metrics("Phase 3 (NumPy)", phase3))
    print(format_metrics("SQL exact", sql_exact))
    print(format_metrics("SQL index (ef 100)", sql_index))

    def same_top1(exact_list, index_list):
        same = 0
        for exact, index in zip(exact_list, index_list):
            if not exact and not index:
                same += 1
            elif exact and index and (
                exact[0].number == index[0].number or abs(exact[0].similarity - index[0].similarity) < 1e-6
            ):
                same += 1
        return same

    print(
        f"\ntop-1 same as exact (or an equal score): duplicates "
        f"{same_top1(exact_pos, index_pos):,} of {len(exact_pos):,}, "
        f"non-duplicates {same_top1(exact_neg, index_neg):,} of {len(exact_neg):,}"
    )

    for name, exact_list, index_list, answers in (
        ("duplicates", exact_pos, index_pos, [set(q["answers"]) for q in queries]),
        ("non-duplicates", exact_neg, index_neg, [set() for _ in exact_neg]),
    ):
        exact_flags = [top_score(f) >= FLAG_AT for f in exact_list]
        index_flags = [top_score(f) >= FLAG_AT for f in index_list]
        lost = sum(e and not i for e, i in zip(exact_flags, index_flags))
        added = sum(i and not e for e, i in zip(exact_flags, index_flags))
        lost_correct = sum(
            e and not i and exact[0].number in ans
            for e, i, exact, ans in zip(exact_flags, index_flags, exact_list, answers)
        )
        print(
            f"flags at {FLAG_AT} ({name}): exact {sum(exact_flags):,}, index {sum(index_flags):,}, "
            f"lost by the index {lost:,} (of which correct duplicates {lost_correct:,}), added {added:,}"
        )


if __name__ == "__main__":
    main()
