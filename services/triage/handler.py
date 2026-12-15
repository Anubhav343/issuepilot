"""The worker's handler for a new issue: prepares the issue, decides, and records each planned action as a dry-run bot_actions row.
Nothing is sent to GitHub here: a repo in live mode is still recorded as dry-run until the posting code exists (Phase 4.7).
"""

import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from services.common.db.models import BotAction, Issue, Repo, WebhookEvent
from services.triage.decide import COMMENT, PlannedAction, decide
from services.triage.store import prepare_issue

log = logging.getLogger(__name__)


def comments_last_hour(session: Session, repo: Repo) -> int:
    since = func.now() - timedelta(hours=1)
    return session.scalar(
        select(func.count())
        .select_from(BotAction)
        .join(Issue, Issue.id == BotAction.issue_id)
        .where(Issue.repo_id == repo.id, BotAction.action_type == COMMENT, BotAction.created_at >= since)
    )


def already_recorded(session: Session, delivery_id: str, action_type: str) -> bool:
    found = session.scalar(
        select(BotAction.id).where(BotAction.delivery_id == delivery_id, BotAction.action_type == action_type).limit(1)
    )
    return found is not None


class TriageHandler:
    def __init__(self, embedder, labeler):
        self.embedder = embedder
        self.labeler = labeler

    def __call__(self, event: WebhookEvent) -> None:
        session = object_session(event)  # the worker's own session, so every write joins its transaction
        prepared = prepare_issue(session, event.payload, self.embedder, self.labeler)
        repo, issue = prepared.repo, prepared.issue

        if repo.kill_switch:
            log.warning("kill switch is on for %s: issue #%s stored, no actions recorded", repo.full_name, issue.number)
            return
        if repo.mode == "live":
            log.warning("%s is in live mode but posting is not built yet: recording dry-run actions only", repo.full_name)

        plans = decide(
            issue.title,
            issue.body or "",
            prepared.candidates,
            prepared.probabilities,
            repo.duplicate_threshold,
            repo.label_threshold,
        )
        for plan in plans:
            self.record(session, event, repo, issue, plan)

    def record(self, session: Session, event: WebhookEvent, repo: Repo, issue: Issue, plan: PlannedAction) -> None:
        if already_recorded(session, event.delivery_id, plan.action_type):
            return
        if plan.action_type == COMMENT and comments_last_hour(session, repo) >= repo.max_comments_per_hour:
            log.warning("hourly comment cap reached for %s: skipping the comment on #%s", repo.full_name, issue.number)
            return
        session.add(
            BotAction(
                issue_id=issue.id,
                delivery_id=event.delivery_id,
                action_type=plan.action_type,
                payload=plan.payload,
                dry_run=True,  
            )
        )
        session.flush() 
