"""Tests for the Redis job queue against the test Redis: ordering, claiming, acking, retries, recovery and markers."""

from services.queue.jobs import JOBS, RETRY, WORKING, Job


def test_a_job_survives_encode_and_decode():
    assert Job.decode(Job(7, 2).encode()) == Job(7, 2)


def test_claim_returns_the_oldest_job_first_and_moves_it_to_working(queue):
    queue.push(Job(1))
    queue.push(Job(2))
    first = queue.claim(1)
    assert Job.decode(first) == Job(1)
    assert queue.client.lrange(WORKING, 0, -1) == [first]
    assert queue.client.llen(JOBS) == 1


def test_claim_on_an_empty_queue_returns_none(queue):
    assert queue.claim(1) is None


def test_ack_removes_the_job_from_working(queue):
    queue.push(Job(1))
    raw = queue.claim(1)
    queue.ack(raw)
    assert queue.client.llen(WORKING) == 0


def test_schedule_retry_moves_the_job_from_working_to_retry(queue):
    queue.push(Job(1))
    raw = queue.claim(1)
    queue.schedule_retry(raw, Job(1, 2), due_at=500.0)
    assert queue.client.llen(WORKING) == 0
    assert queue.client.zscore(RETRY, Job(1, 2).encode()) == 500.0


def test_release_due_moves_only_jobs_that_are_due(queue):
    queue.client.zadd(RETRY, {Job(1, 2).encode(): 100.0, Job(2, 2).encode(): 900.0})
    assert queue.release_due(now=500.0) == 1
    assert queue.client.lrange(JOBS, 0, -1) == [Job(1, 2).encode()]
    assert queue.client.zcard(RETRY) == 1


def test_recover_working_puts_claimed_jobs_back_on_the_queue(queue):
    queue.push(Job(1))
    queue.push(Job(2))
    queue.claim(1)
    queue.claim(1)
    assert queue.recover_working() == 2
    assert queue.client.llen(WORKING) == 0
    assert queue.client.llen(JOBS) == 2


def test_mark_seen_is_true_once_then_false(queue):
    assert queue.mark_seen(1, 7, "opened", 60) is True
    assert queue.mark_seen(1, 7, "opened", 60) is False


def test_mark_seen_keeps_different_issues_and_actions_apart(queue):
    assert queue.mark_seen(1, 7, "opened", 60) is True
    assert queue.mark_seen(1, 8, "opened", 60) is True
    assert queue.mark_seen(1, 7, "reopened", 60) is True


def test_clear_seen_allows_the_marker_again(queue):
    queue.mark_seen(1, 7, "opened", 60)
    queue.clear_seen(1, 7, "opened")
    assert queue.mark_seen(1, 7, "opened", 60) is True


def test_a_marker_expires(queue):
    queue.mark_seen(1, 7, "opened", 60)
    keys = queue.client.keys("issuepilot:seen:*")
    assert 0 < queue.client.ttl(keys[0]) <= 60
