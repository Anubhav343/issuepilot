"""Finds the issues most similar to a stored one: issue id in, ranked older issues of the same repo with cosine similarity out.
Uses the HNSW index with iterative scan so the repo and date filters never return fewer rows than asked for.
"""

from dataclasses import dataclass

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from services.common.db.models import Issue

DEFAULT_EF_SEARCH = 100  # recall 0.988 with iterative scan in measure_recall; 0.917 without it


@dataclass(frozen=True)
class SimilarIssue:
    issue_id: int
    number: int
    similarity: float


def find_similar(
    session: Session,
    issue_id: int,
    limit: int = 20,
    ef_search: int = DEFAULT_EF_SEARCH,
) -> list[SimilarIssue]:
    issue = session.get(Issue, issue_id)
    if issue is None:
        raise ValueError(f"issue {issue_id} does not exist")
    if issue.embedding is None:
        raise ValueError(f"issue {issue_id} has no embedding yet")

    session.execute(select(func.set_config("hnsw.ef_search", str(int(ef_search)), True)))  # true = this transaction only
    session.execute(select(func.set_config("hnsw.iterative_scan", "relaxed_order", True)))  # without it the filter can leave fewer than limit rows

    distance = Issue.embedding.cosine_distance(issue.embedding)
    nearest = (
        select(Issue.id.label("id"), Issue.number.label("number"), distance.label("distance"))
        .where(
            Issue.repo_id == issue.repo_id,
            tuple_(Issue.created_at, Issue.number) < tuple_(issue.created_at, issue.number),  # (created_at, number) matches Phase 3 and breaks same-second ties
        )
        .order_by(distance)
        .limit(limit)
        .subquery()
    )

    rows = session.execute(select(nearest).order_by(nearest.c.distance)).all()  # relaxed_order returns rows out of order, so sort again
    return [SimilarIssue(row.id, row.number, 1.0 - row.distance) for row in rows]
