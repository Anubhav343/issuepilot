"""Prints EXPLAIN (ANALYZE, BUFFERS) plans for the similarity query: index with filter, exact with filter, index without filter.
A one-off look at why the index slows down for old issues; development database only.
"""

import argparse

from sqlalchemy import func, select, text, tuple_
from sqlalchemy.dialects import postgresql

from services.common.config import database_url
from services.common.db.load_embeddings import check_development_database
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.common.db.models import Issue
from services.common.db.similar import DEFAULT_EF_SEARCH

LIMIT = 20


def build_statement(issue, filtered):
    distance = Issue.embedding.cosine_distance(issue.embedding)
    statement = select(Issue.id, Issue.number, distance.label("distance")).order_by(distance).limit(LIMIT)
    if filtered:
        statement = statement.where(
            Issue.repo_id == issue.repo_id,
            tuple_(Issue.created_at, Issue.number) < tuple_(issue.created_at, issue.number),
        )
    return statement


def explain(session, statement, exact):
    sql = str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    try:
        if exact:
            session.execute(text("SET LOCAL enable_indexscan = off"))
        else:
            session.execute(select(func.set_config("hnsw.ef_search", str(DEFAULT_EF_SEARCH), True)))
            session.execute(select(func.set_config("hnsw.iterative_scan", "relaxed_order", True)))
        rows = session.connection().exec_driver_sql("EXPLAIN (ANALYZE, BUFFERS) " + sql).all()
        return "\n".join(row[0] for row in rows)
    finally:
        session.rollback()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--number", type=int, default=None, help="issue number to search for")
    args = parser.parse_args()

    url = database_url()
    check_development_database(url)
    engine = make_engine(url)
    with make_session_factory(engine)() as session:
        if args.number:
            issue = session.scalar(select(Issue).where(Issue.number == args.number))
        else:
            total = session.scalar(select(func.count()).select_from(Issue))
            issue = session.scalar(select(Issue).order_by(Issue.created_at, Issue.number).offset(total // 2).limit(1))
        if issue is None or issue.embedding is None:
            raise SystemExit("that issue is not in the database or has no embedding")
        print(f"query issue #{issue.number}, created {issue.created_at}\n")

        for title, filtered, exact in (
            ("1. index, repo and date filter (what the bot runs)", True, False),
            ("2. exact, repo and date filter", True, True),
            ("3. index, no filter", False, False),
        ):
            print(f"=== {title}")
            print(explain(session, build_statement(issue, filtered), exact))
            print()
    engine.dispose()


if __name__ == "__main__":
    main()
