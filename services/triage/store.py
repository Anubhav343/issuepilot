"""Prepares one new issue for the decision step: webhook payload in, stored issue, saved prediction and older candidates out.
Everything runs in the caller's session and transaction, and a rerun replaces its own rows, so a retry never leaves duplicates.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from services.common.db.models import DuplicateCandidate, Issue, Prediction, Repo
from services.common.db.similar import find_similar
from services.triage.decide import Candidate
from services.worker.worker import PermanentError

CANDIDATE_LIMIT = 20


@dataclass(frozen=True)
class Prepared:
    repo: Repo
    issue: Issue
    probabilities: dict
    candidates: list


def clean(text):
    return None if text is None else text.replace("\x00", "")  


def find_repo(session: Session, payload: dict) -> Repo:
    try:
        github_id = payload["repository"]["id"]
    except (KeyError, TypeError) as error:
        raise PermanentError("payload lacks the repository id") from error
    repo = session.scalar(select(Repo).where(Repo.github_id == github_id))
    if repo is None:
        raise PermanentError(f"repository {github_id} is not registered") 
    return repo


def parse_issue(payload: dict) -> dict:
    try:
        issue = payload["issue"]
        return {
            "number": issue["number"],
            "title": clean(issue["title"]),
            "body": clean(issue.get("body")),  
            "created_at": datetime.fromisoformat(issue["created_at"]),
        }
    except (KeyError, TypeError, ValueError) as error:
        raise PermanentError(f"payload lacks a usable issue: {error!r}") from error


def upsert_issue(session: Session, repo: Repo, fields: dict, vector: list, model_label: str) -> Issue:
    values = {"repo_id": repo.id, "state": "open", "embedding": vector, "embedding_model": model_label, **fields}
    statement = insert(Issue).values(**values)
    statement = statement.on_conflict_do_update(
        index_elements=["repo_id", "number"], 
        set_={
            "title": statement.excluded.title,
            "body": statement.excluded.body,
            "created_at": statement.excluded.created_at,
            "embedding": statement.excluded.embedding,
            "embedding_model": statement.excluded.embedding_model,
        },
    ).returning(Issue.id)
    issue_id = session.execute(statement).scalar_one()
    return session.get(Issue, issue_id, populate_existing=True) 


def save_prediction(session: Session, issue: Issue, labeler, probabilities: dict) -> None:
    label = max(probabilities, key=probabilities.get)
    session.execute(
        delete(Prediction).where(
            Prediction.issue_id == issue.id,
            Prediction.model_name == labeler.name,
            Prediction.model_version == labeler.version,
        )
    )
    session.add(
        Prediction(
            issue_id=issue.id,
            model_name=labeler.name,
            model_version=labeler.version,
            predicted_label=label,
            confidence=probabilities[label],
        )
    )
    session.flush()


def save_candidates(session: Session, issue: Issue, found: list) -> list:
    session.execute(delete(DuplicateCandidate).where(DuplicateCandidate.issue_id == issue.id))
    session.add_all(
        DuplicateCandidate(issue_id=issue.id, candidate_issue_id=f.issue_id, similarity=f.similarity) for f in found
    )
    session.flush()
    rows = {row.id: row for row in session.scalars(select(Issue).where(Issue.id.in_([f.issue_id for f in found])))}
    return [
        Candidate(f.issue_id, f.number, f.similarity, rows[f.issue_id].title, rows[f.issue_id].body or "")
        for f in found
    ]


def prepare_issue(session: Session, payload: dict, embedder, labeler, limit: int = CANDIDATE_LIMIT) -> Prepared:
    repo = find_repo(session, payload)
    fields = parse_issue(payload)
    vector = embedder.embed(fields["title"], fields["body"])  # embedded first so one upsert saves the text and the vector together
    issue = upsert_issue(session, repo, fields, vector, embedder.label)
    probabilities = labeler.predict(issue.title, issue.body)
    save_prediction(session, issue, labeler, probabilities)
    found = find_similar(session, issue.id, limit=limit)
    candidates = save_candidates(session, issue, found)
    return Prepared(repo, issue, probabilities, candidates) 
