"""Turns an issue, its label probabilities and its nearest older issues into planned actions; rules only, no database, model or network.
The only plans are a duplicate comment and a label: nothing here can close, edit or delete an issue.
"""

from dataclasses import dataclass

from ml.retrieval.guards import veto_reason

COMMENT = "comment"
LABEL = "label"


@dataclass(frozen=True)
class Candidate:
    issue_id: int
    number: int
    similarity: float
    title: str
    body: str


@dataclass(frozen=True)
class PlannedAction:
    action_type: str
    payload: dict


def duplicate_comment_text(number):
    return (
        f"Possible duplicate of #{number}. "
        "This comment was posted automatically; a maintainer should confirm before closing anything."
    )


def plan_duplicate_comment(title, body, candidates, duplicate_threshold):
    if not candidates:
        return None
    top = max(candidates, key=lambda c: c.similarity)  # only the closest older issue is ever considered
    if top.similarity < duplicate_threshold:
        return None
    query = {"title": title, "body": body}
    match = {"title": top.title, "body": top.body}
    if veto_reason(query, match) is not None:
        return None
    return PlannedAction(
        COMMENT,
        {
            "body": duplicate_comment_text(top.number),
            "duplicate_of": top.number,
            "similarity": round(top.similarity, 4),
        },
    )


def plan_label(probabilities, label_threshold):
    if label_threshold is None or not probabilities:  # a repo with no cutoff chosen gets no labels
        return None
    label = max(probabilities, key=probabilities.get)
    confidence = probabilities[label]
    if confidence < label_threshold:
        return None
    return PlannedAction(LABEL, {"label": label, "confidence": round(confidence, 4)})


def decide(title, body, candidates, probabilities, duplicate_threshold, label_threshold):
    plans = [
        plan_label(probabilities, label_threshold),
        plan_duplicate_comment(title, body, candidates, duplicate_threshold),
    ]
    return [plan for plan in plans if plan is not None]
