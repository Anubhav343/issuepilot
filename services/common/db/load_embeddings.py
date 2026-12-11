"""Loads the Phase 3 issue pool and its embeddings into the issues table: pool.jsonl and vectors.npy in, upserted rows out.
Aligns rows to vectors by issue number before writing, and refuses to touch a database whose name ends in _test.
"""

import argparse
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from services.common.config import database_url
from services.common.db.mk_eng_session import make_engine, make_session_factory
from services.common.db.models import Issue, Repo

DEFAULT_RUN = "bge-stripped"
DEFAULT_REPO = "microsoft/vscode"


def check_development_database(url: str) -> None:
    database = make_url(url).database or ""
    if database.endswith("_test"):
        raise RuntimeError(
            f"Refusing to load into {database!r}: that is a test database"
        )


def model_label(meta: dict) -> str:
    label = meta["model_id"]
    if meta.get("strip_template"):
        label += "+template-stripped"
    return label


def check_alignment(rows: list[dict], numbers) -> None:
    if len(rows) != len(numbers):
        raise ValueError(f"{len(rows)} pool rows but {len(numbers)} vectors")
    for position, (row, number) in enumerate(zip(rows, numbers)):
        if row["number"] != int(number):
            raise ValueError(
                f"row {position}: pool has issue {row['number']}, vectors have {int(number)}"
            )


def get_or_create_repo(session: Session, github_id: int, full_name: str) -> Repo:
    repo = session.scalar(select(Repo).where(Repo.github_id == github_id))
    if repo is None:
        repo = Repo(github_id=github_id, full_name=full_name)
        session.add(repo)
        session.flush()
    return repo


def load_issues(
    session: Session,
    repo_id: int,
    rows: list[dict],
    vectors,
    model_name: str,
    batch_size: int = 1000,
) -> int:
    written = 0
    for start in range(0, len(rows), batch_size):
        batch = []
        for row, vector in zip(rows[start : start + batch_size], vectors[start : start + batch_size]):
            batch.append(
                {
                    "repo_id": repo_id,
                    "number": row["number"],
                    "title": row["title"].replace("\x00", ""),  # Postgres text cannot store NUL characters
                    "body": row["body"].replace("\x00", ""),
                    "state": row["state"],
                    "created_at": datetime.fromisoformat(row["created_at"]),
                    "embedding": [float(x) for x in vector],
                    "embedding_model": model_name,
                }
            )

        statement = insert(Issue)
        statement = statement.on_conflict_do_update(
            index_elements=["repo_id", "number"],
            set_={
                "title": statement.excluded.title,
                "body": statement.excluded.body,
                "state": statement.excluded.state,
                "created_at": statement.excluded.created_at,
                "embedding": statement.excluded.embedding,
                "embedding_model": statement.excluded.embedding_model,
            },
        )
        session.execute(statement, batch)
        session.commit()
        written += len(batch)
    return written


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--github-id", type=int, required=True, help="the repository's GitHub id")
    parser.add_argument("--full-name", default=DEFAULT_REPO)
    parser.add_argument("--run", default=DEFAULT_RUN, help="folder name under data/embeddings")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--limit", type=int, default=None, help="only the first N issues")
    args = parser.parse_args()

    from ml.data.split_dataset import PROCESSED, read_rows
    from ml.retrieval.embed import OUT_ROOT, load_embeddings

    url = database_url()
    check_development_database(url)

    vectors, numbers, meta = load_embeddings(OUT_ROOT / args.run)
    rows = read_rows(PROCESSED / "pool.jsonl")
    if args.limit:
        rows = rows[: args.limit]
        vectors = vectors[: args.limit]
        numbers = numbers[: args.limit]
    check_alignment(rows, numbers)

    engine = make_engine(url)
    with make_session_factory(engine)() as session:
        repo = get_or_create_repo(session, args.github_id, args.full_name)
        session.commit()
        print(f"repo {repo.full_name} (id {repo.id}); loading {len(rows):,} issues")

        written = load_issues(session, repo.id, rows, vectors, model_label(meta), args.batch_size)

        total = session.scalar(select(func.count()).select_from(Issue).where(Issue.repo_id == repo.id))
        with_vector = session.scalar(
            select(func.count()).select_from(Issue).where(Issue.repo_id == repo.id, Issue.embedding.is_not(None))
        )
        print(f"wrote {written:,} rows; the repo now has {total:,} issues, {with_vector:,} with a vector")
    engine.dispose()


if __name__ == "__main__":
    main()
