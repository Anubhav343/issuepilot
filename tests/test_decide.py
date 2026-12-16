"""Tests for the triage decision rules: duplicate comment, label cutoff and the combined plan."""

from services.triage.decide import COMMENT, LABEL, Candidate, decide, plan_duplicate_comment, plan_label

TITLE = "Terminal crashes when I open a second split pane"
BODY = "Open the terminal, split it twice and the window closes without any error message at all"
OTHER_BODY = "Splitting the terminal pane twice makes the whole window close with no message shown"
THRESHOLD = 0.95


def candidate(number, similarity, title=TITLE, body=OTHER_BODY):
    return Candidate(issue_id=number + 1000, number=number, similarity=similarity, title=title, body=body)


def test_duplicate_planned_at_the_threshold_but_not_below():
    at = plan_duplicate_comment(TITLE, BODY, [candidate(7, 0.95)], THRESHOLD)
    below = plan_duplicate_comment(TITLE, BODY, [candidate(7, 0.9499)], THRESHOLD)
    assert at.action_type == COMMENT
    assert at.payload["duplicate_of"] == 7
    assert "#7" in at.payload["body"]
    assert below is None


def test_only_the_closest_candidate_counts():
    plan = plan_duplicate_comment(TITLE, BODY, [candidate(3, 0.97), candidate(9, 0.99)], THRESHOLD)
    assert plan.payload["duplicate_of"] == 9
    assert plan_duplicate_comment(TITLE, BODY, [candidate(3, 0.5), candidate(9, 0.9)], THRESHOLD) is None


def test_no_candidates_means_no_comment():
    assert plan_duplicate_comment(TITLE, BODY, [], THRESHOLD) is None


def test_guard_veto_cancels_the_comment():
    leak_a = "[13e] potential listener LEAK detected, having 717 listeners already."
    leak_b = "[915] potential listener LEAK detected, having 717 listeners already."
    plan = plan_duplicate_comment(leak_a, BODY, [candidate(5, 0.99, title=leak_b)], THRESHOLD)
    assert plan is None
    empty = plan_duplicate_comment("Bug report", "", [candidate(5, 0.99, title="Bug report", body="")], THRESHOLD)
    assert empty is None


def test_label_planned_at_the_cutoff_and_not_below():
    probs = {"bug": 0.7, "feature": 0.2, "question": 0.1}
    at = plan_label(probs, 0.7)
    assert at.action_type == LABEL
    assert at.payload["label"] == "bug"
    assert plan_label(probs, 0.71) is None


def test_no_cutoff_means_labels_are_off():
    assert plan_label({"bug": 0.99, "feature": 0.0, "question": 0.01}, None) is None


def test_decide_returns_both_plans_or_none():
    probs = {"bug": 0.1, "feature": 0.85, "question": 0.05}
    both = decide(TITLE, BODY, [candidate(7, 0.97)], probs, THRESHOLD, 0.8)
    assert sorted(p.action_type for p in both) == [COMMENT, LABEL]
    assert decide(TITLE, BODY, [candidate(7, 0.5)], probs, THRESHOLD, 0.9) == []
