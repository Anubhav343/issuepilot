"""Times find_similar through the HNSW index and exactly for issues of increasing age.
Shows where the date filter makes the index slower than exact search, to set a fallback rule.
Development database only; each query is cut off after --timeout seconds.
"""

import argparse
import statistics
import time

from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from services.common.config import database_url
from services.common.db.load_embeddings import check_development_database
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.common.db.models import Issue
from services.common.db.similar import find_similar

SHARES = (0.001, 0.005, 0.02, 0.05, 0.10, 0.25, 0.50, 0.90, 0.999)


def timed(session, issue_id, exact, timeout_seconds):
    try:
        session.execute(text(f"SET LOCAL statement_timeout = {int(timeout_seconds * 1000)}"))
        if exact:
            session.execute(text("SET LOCAL enable_indexscan = off"))  # exact search: skip the HNSW index
        started = time.perf_counter()
        find_similar(session, issue_id)
        return time.perf_counter() - started
    except OperationalError:
        return None  # the statement timeout fired
    finally:
        session.rollback()  # ends the transaction so SET LOCAL does not leak


def median_ms(session, issue_id, exact, repeats, timeout_seconds):
    timed(session, issue_id, exact, timeout_seconds)  # warm-up, not counted
    runs = [timed(session, issue_id, exact, timeout_seconds) for _ in range(repeats)]
    if any(run is None for run in runs):
        return "timeout"
    return f"{statistics.median(runs) * 1000:.1f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()

    url = database_url()
    check_development_database(url)
    engine = make_engine(url)
    with make_session_factory(engine)() as session:
        total = session.scalar(select(func.count()).select_from(Issue))
        print(f"{total:,} issues; median of {args.repeats} runs after one warm-up\n")
        print(f"{'older share':>11}{'older':>9}  {'issue':<9}{'index ms':>10}{'exact ms':>10}")
        for share in SHARES:
            offset = int(share * total)
            issue = session.execute(
                select(Issue.id, Issue.number).order_by(Issue.created_at, Issue.number).offset(offset).limit(1)
            ).one()
            index_ms = median_ms(session, issue.id, False, args.repeats, args.timeout)
            exact_ms = median_ms(session, issue.id, True, args.repeats, args.timeout)
            print(f"{share:>11.1%}{offset:>9,}  #{issue.number:<8}{index_ms:>10}{exact_ms:>10}", flush=True)
    engine.dispose()


if __name__ == "__main__":
    main()
