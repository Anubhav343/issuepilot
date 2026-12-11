"""Tests for extract_original on real maintainer comment forms, hedges, bots, other repos and conflicts."""

import pytest

from ml.retrieval.duplicate_pairs import extract_original


def comment(login, body, kind="User"):
    return {"user": {"login": login, "type": kind}, "body": body}


REAL_ONE_LINERS = [
    (266171, "/duplicate of #266170", 266170),
    (88003, "/duplicate https://github.com/microsoft/vscode/issues/76548", 76548),
    (214578, "/duplicate of https://github.com/microsoft/vscode/issues/214412", 214412),
    (301280, "Duplicate of https://github.com/microsoft/vscode/issues/282590", 282590),
    (97868, "Duplicate of #97871", 97871),
    (12991, "/duplicate https://github.com/Microsoft/vscode/issues/38128", 38128),
    (123143, "/duplicate https://github.com/microsoft/vscode/issues/123086", 123086),
    (116492, "/duplicate of #116060", 116060),
    (114110, "Duplicate of https://github.com/microsoft/vscode/issues/107383 . Unfortunately, this is an upstream Electron problem.", 107383),
    (142226, "/duplicate of #141349", 141349),
    (302654, "Duplicate of https://github.com/microsoft/vscode/issues/301267", 301267),
    (323799, "/duplicate of #323798", 323798),
    (49860, "Duplicate of #40518", 40518),
]


@pytest.mark.parametrize("issue, body, expected", REAL_ONE_LINERS)
def test_real_one_liners(issue, body, expected):
    result = extract_original(issue, [comment("maintainer", body)])
    assert result is not None
    assert result.number == expected


def test_statement_on_its_own_line_after_other_text():
    body = (
        "Please check latest insiders. It should be fixed\n\n"
        "Duplicate of https://github.com/Microsoft/vscode/issues/58127"
    )
    assert extract_original(58266, [comment("sandy081", body)]).number == 58127


def test_hedge_then_maintainer_statement_uses_the_maintainer():
    comments = [
        comment("kai-wei-mo", "might be a duplicate of https://github.com/microsoft/vscode/issues/256584"),
        comment("yonilevy", "https://github.com/user-attachments/assets/62d2920e-e4be-4d4f-87ed-d99ad4bd0832"),
        comment("yonilevy", "> might be a duplicate of [#256584](https://github.com/microsoft/vscode/issues/256584)\n\nah, yes I believe it's the same issue!"),
        comment("lszomoru", "Closing as duplicate of https://github.com/microsoft/vscode/issues/256584"),
    ]
    assert extract_original(258317, comments).number == 256584


def test_hedges_alone_do_not_count():
    comments = [
        comment("kai-wei-mo", "might be a duplicate of https://github.com/microsoft/vscode/issues/256584"),
        comment("yonilevy", "> might be a duplicate of [#256584](https://github.com/microsoft/vscode/issues/256584)\n\nah, yes I believe it's the same issue!"),
    ]
    assert extract_original(258317, comments) is None


def test_pull_request_link_is_not_a_duplicate_statement():
    comments = [comment("roblourens", "https://github.com/microsoft/vscode/pull/232205")]
    assert extract_original(232627, comments) is None


def test_will_be_fixed_as_part_of_is_left_unresolved_on_purpose():
    comments = [comment("isidorn", "Will be fixed as part of https://github.com/Microsoft/vscode/issues/67970")]
    assert extract_original(68394, comments) is None


def test_question_asking_which_issue_is_unresolved():
    comments = [
        comment("vscode-triage-bot[bot]", "Thanks for creating this issue! We figured it's covering the same as another one we already have.", kind="Bot"),
        comment("pjbgf", "@bpasero Do you mind pointing out what other issue covers the same requirement, as I could not find it?"),
    ]
    assert extract_original(93726, comments) is None


def test_bot_candidate_suggestions_are_ignored():
    body = (
        "(Experimental duplicate detection)\n"
        "Thanks for submitting this issue. Please also check if it is already covered by an existing one, like:\n"
        "- [Allow to close multiple tabs without moving the mouse after closing one (#40290)]"
        "(https://www.github.com/microsoft/vscode/issues/40290) <!-- score: 0.486 -->"
    )
    assert extract_original(123143, [comment("vscodebot[bot]", body, kind="Bot")]) is None


def test_bot_statement_is_ignored():
    comments = [comment("some-bot[bot]", "/duplicate of #5", kind="Bot")]
    assert extract_original(9, comments) is None


def test_other_repository_is_dropped():
    comments = [comment("Tyriar", "/duplicate https://github.com/microsoft/terminal/issues/1810")]
    assert extract_original(88003, comments) is None


def test_self_reference_is_ignored():
    assert extract_original(266171, [comment("m", "/duplicate of #266171")]) is None


def test_quoted_reply_is_ignored():
    comments = [comment("someone", "> /duplicate of #5\n\nthanks!")]
    assert extract_original(9, comments) is None


def test_last_statement_wins_and_conflict_is_visible():
    comments = [comment("a", "/duplicate of #5"), comment("b", "Duplicate of #7")]
    result = extract_original(9, comments)
    assert result.number == 7
    assert result.all_numbers == (5, 7)


def test_windows_line_endings():
    body = "Thanks for the report.\r\n\r\n/duplicate of #12\r\n"
    assert extract_original(30, [comment("m", body)]).number == 12


def test_missing_user_and_empty_body_do_not_crash():
    comments = [{"user": None, "body": None}, {"user": {"login": "m"}, "body": ""}]
    assert extract_original(1, comments) is None
