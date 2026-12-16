"""Redis job queue: the receiver pushes webhook event ids, the worker claims, acks and reschedules them.
A claimed job waits in the working list until acked, so a crash never loses it; a job is a small JSON string.
"""

import json
from dataclasses import dataclass

from redis import Redis

JOBS = "issuepilot:jobs"
WORKING = "issuepilot:working"
RETRY = "issuepilot:retry"
SEEN = "issuepilot:seen"


@dataclass(frozen=True)
class Job:
    event_id: int
    attempt: int = 1

    def encode(self) -> str:
        return json.dumps({"event_id": self.event_id, "attempt": self.attempt}, sort_keys=True)  # a stable string, because LREM removes by exact text

    @classmethod
    def decode(cls, raw: str) -> "Job":
        data = json.loads(raw)
        return cls(event_id=int(data["event_id"]), attempt=int(data["attempt"]))


class JobQueue:
    def __init__(self, client: Redis):
        self.client = client

    @classmethod
    def from_url(cls, url: str, socket_timeout: float = 2.0) -> "JobQueue":
        client = Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=socket_timeout,
            socket_timeout=socket_timeout,
        )
        return cls(client)

    def push(self, job: Job) -> None:
        self.client.lpush(JOBS, job.encode())

    def claim(self, block_seconds: int = 5) -> str | None:
        return self.client.blmove(JOBS, WORKING, block_seconds, src="RIGHT", dest="LEFT")  # one atomic step, so a crash cannot lose the job in between

    def ack(self, raw: str) -> None:
        self.client.lrem(WORKING, 1, raw)

    def schedule_retry(self, raw: str, job: Job, due_at: float) -> None:
        pipe = self.client.pipeline(transaction=True)
        pipe.zadd(RETRY, {job.encode(): due_at})
        pipe.lrem(WORKING, 1, raw)
        pipe.execute()

    def release_due(self, now: float) -> int:
        released = 0
        for raw in self.client.zrangebyscore(RETRY, "-inf", now):
            pipe = self.client.pipeline(transaction=True)
            pipe.zrem(RETRY, raw)
            pipe.lpush(JOBS, raw)
            pipe.execute()
            released += 1
        return released

    def recover_working(self) -> int:
        moved = 0
        while self.client.lmove(WORKING, JOBS, src="LEFT", dest="RIGHT") is not None:  # right end of jobs is the end the worker claims from
            moved += 1
        return moved

    def mark_seen(self, repo_github_id: int, number: int, action: str, ttl_seconds: int) -> bool:
        key = f"{SEEN}:{repo_github_id}:{number}:{action}"
        return bool(self.client.set(key, 1, nx=True, ex=ttl_seconds))

    def clear_seen(self, repo_github_id: int, number: int, action: str) -> None:
        self.client.delete(f"{SEEN}:{repo_github_id}:{number}:{action}")
