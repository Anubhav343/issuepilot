"""Measures HNSW recall and latency against exact search on sampled issues, for plain and bot-style filtered queries.
Recall is the share of the exact top-k the index also returns; "short" is the share of searches returning fewer rows than exact.
"""

import argparse
import random
import statistics
import time

import numpy as np
from sqlalchemy import select, text, tuple_
from sqlalchemy.dialects import postgresql

from services.common.config import database_url
from services.common.db.load_embeddings import check_development_database
from services.common.db.mk_eng_session import make_engine
from services.common.db.models import Issue

INDEX_NAME = "ix_issues_embedding_hnsw"


def search_statement(query, k, mode):
    distance = Issue.embedding.cosine_distance(query["embedding"])
    if mode == "product":
        return (
            select(Issue.id, Issue.number)
            .where(
                Issue.repo_id == query["repo_id"],
                tuple_(Issue.created_at, Issue.number) < tuple_(query["created_at"], query["number"]),
            )
            .order_by(distance)
            .limit(k)
        )
    return select(Issue.id, Issue.number).order_by(distance).limit(k + 1)  # k + 1 because the query issue is its own nearest neighbour


def run_queries(engine, queries, k, mode, exact, ef=None, iterative=False):
    results, seconds, plan = [], [], ""
    with engine.connect() as connection:
        with connection.begin():
            if exact:
                connection.execute(text("SET LOCAL enable_indexscan = off"))
            else:
                connection.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef)}"))
                if iterative:
                    connection.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))

            for position, query in enumerate(queries):
                statement = search_statement(query, k, mode)
                if position == 0:
                    plan = explain(connection, statement)
                started = time.perf_counter()
                rows = connection.execute(statement).all()
                seconds.append(time.perf_counter() - started)
                if mode == "plain":
                    rows = [r for r in rows if r.id != query["id"]][:k]
                results.append(rows)
    return results, seconds, plan


def explain(connection, statement):
    try:
        sql = str(
            statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
        )
        lines = connection.exec_driver_sql("EXPLAIN " + sql).all()
        return "\n".join(line[0] for line in lines)
    except Exception as error:
        return f"plan unavailable ({error.__class__.__name__})"


def mean_recall(exact_results, approx_results):
    scores = []
    for exact, approx in zip(exact_results, approx_results):
        wanted = {r.id for r in exact}
        if wanted:
            scores.append(len(wanted & {r.id for r in approx}) / len(wanted))
    return sum(scores) / len(scores) if scores else float("nan")


def share_short(exact_results, approx_results):
    short = sum(len(a) < len(e) for e, a in zip(exact_results, approx_results))
    return short / len(exact_results)


def milliseconds(seconds):
    ordered = sorted(seconds)
    median = statistics.median(ordered) * 1000
    p95 = ordered[int(0.95 * (len(ordered) - 1))] * 1000
    return median, p95


def index_exists(engine):
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT 1 FROM pg_indexes WHERE indexname = :name"), {"name": INDEX_NAME}
        ).first()
    return found is not None


def sample_queries(engine, count, seed):
    with engine.connect() as connection:
        everyone = connection.execute(
            select(Issue.id).where(Issue.embedding.is_not(None))
        ).scalars().all()
        chosen = random.Random(seed).sample(everyone, min(count, len(everyone)))
        rows = connection.execute(
            select(Issue.id, Issue.number, Issue.repo_id, Issue.created_at, Issue.embedding)
            .where(Issue.id.in_(chosen))
        ).all()
    return [dict(row._mapping) for row in rows]


def check_against_numpy(queries, exact_plain, run_dir):
    from ml.retrieval.embed import OUT_ROOT, load_embeddings

    vectors, numbers, _ = load_embeddings(OUT_ROOT / run_dir)
    position = {int(n): i for i, n in enumerate(numbers)}
    agree = checked = 0
    for query, rows in zip(queries, exact_plain):
        if not rows or query["number"] not in position:
            continue
        i = position[query["number"]]
        scores = vectors @ vectors[i]
        scores[i] = -np.inf
        checked += 1
        agree += int(numbers[int(np.argmax(scores))]) == rows[0].number
    return agree, checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", type=int, default=300)
    parser.add_argument("--k", type=int, default=20)
    parser.add_argument("--ef", type=int, nargs="+", default=[40, 100, 200])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--run", default="bge-stripped")
    args = parser.parse_args()

    url = database_url()
    check_development_database(url)
    engine = make_engine(url)

    queries = sample_queries(engine, args.queries, args.seed)
    has_index = index_exists(engine)
    print(f"{len(queries)} query issues, k={args.k}, index {'present' if has_index else 'NOT built yet'}")

    header = f"{'mode':<8}{'search':<28}{'recall':>8}{'short':>8}{'median ms':>11}{'p95 ms':>9}  index used"
    print(header)
    exact_plain = None
    for mode in ("plain", "product"):
        exact, seconds, _ = run_queries(engine, queries, args.k, mode, exact=True)
        median, p95 = milliseconds(seconds)
        print(f"{mode:<8}{'exact':<28}{1.0:>8.3f}{0.0:>8.1%}{median:>11.2f}{p95:>9.2f}  -")
        if mode == "plain":
            exact_plain = exact
        if not has_index:
            continue

        configs = [(ef, False) for ef in args.ef]
        if mode == "product":
            configs += [(ef, True) for ef in args.ef]
        for ef, iterative in configs:
            approx, seconds, plan = run_queries(
                engine, queries, args.k, mode, exact=False, ef=ef, iterative=iterative
            )
            median, p95 = milliseconds(seconds)
            label = f"hnsw ef={ef}" + (" iterative" if iterative else "")
            used = "yes" if INDEX_NAME in plan else "NO"
            print(
                f"{mode:<8}{label:<28}{mean_recall(exact, approx):>8.3f}"
                f"{share_short(exact, approx):>8.1%}{median:>11.2f}{p95:>9.2f}  {used}"
            )

    agree, checked = check_against_numpy(queries, exact_plain, args.run)
    print(f"\nexact SQL top-1 equals the NumPy top-1 for {agree} of {checked} query issues")
    engine.dispose()


if __name__ == "__main__":
    main()
