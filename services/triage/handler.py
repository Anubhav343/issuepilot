"""The worker's handler for a new issue: prepares the issue, decides, and records each planned action; in live mode it posts to GitHub first.
Each live action is committed right after it is posted, so a retry sees what was already sent and never posts it twice.
"""

import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from services.common.db.models import BotAction, Issue, Repo, WebhookEvent
from services.github.client import GitHubError
from services.triage.decide import COMMENT, PlannedAction, decide
from services.triage.labels import github_label
from services.triage.store import prepare_issue
from services.worker.worker import PermanentError

log = logging.getLogger(__name__)

PERMANENT_STATUSES = {404, 410, 422}  # the request itself is wrong, so a retry cannot fix it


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
    def __init__(self, embedder, labeler, github=None):
        self.embedder = embedder
        self.labeler = labeler
        self.github = github

    def __call__(self, event: WebhookEvent) -> None:
        session = object_session(event)  # the worker's own session, so every write joins its transaction
        prepared = prepare_issue(session, event.payload, self.embedder, self.labeler)
        repo, issue = prepared.repo, prepared.issue

        if repo.kill_switch:
            log.warning("kill switch is on for %s: issue #%s stored, no actions recorded", repo.full_name, issue.number)
            return
        if repo.mode == "live" and (self.github is None or repo.installation_id is None):
            raise PermanentError(f"{repo.full_name} is live but has no GitHub installation to post with")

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

        live = repo.mode == "live"
        payload = dict(plan.payload)
        github_object_id = None
        if live:
            github_object_id, posted = self.post(repo, issue, plan)
            payload.update(posted)
        session.add(
            BotAction(
                issue_id=issue.id,
                delivery_id=event.delivery_id,
                action_type=plan.action_type,
                payload=payload,
                dry_run=not live,
                github_object_id=github_object_id,
            )
        )
        session.flush()  # so the next action's cap count sees this row
        if live:
            session.commit()  # a posted comment cannot be rolled back, so the row saying it was posted must be saved now

    def post(self, repo: Repo, issue: Issue, plan: PlannedAction) -> tuple:
        try:
            if plan.action_type == COMMENT:
                result = self.github.post_comment(repo.installation_id, repo.full_name, issue.number, plan.payload["body"])
                return result["id"], {"html_url": result["html_url"]}
            name = github_label(plan.payload["label"])
            self.github.add_labels(repo.installation_id, repo.full_name, issue.number, [name])
            return None, {"github_label": name}
        except GitHubError as error:
            if error.status_code in PERMANENT_STATUSES:
                raise PermanentError(str(error)) from error
            raise
