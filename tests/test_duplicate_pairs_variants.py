"""Tests for extract_original on extra wordings (dupe, closing as duplicate) and on forms that must stay unresolved."""

import pytest

from ml.retrieval.duplicate_pairs import extract_original


def comment(login, body, kind="User"):
    return {"user": {"login": login, "type": kind}, "body": body}


NEWLY_RESOLVED = [
    (15210, "Dup of https://github.com/Microsoft/vscode/issues/4338", 4338),
    (73837, "Dupe of #5940", 5940),
    (187089, "\\duplicate #143968", 143968),
    (45425, "Duplicate https://github.com/Microsoft/vscode/issues/41195", 41195),
    (23266, "Duplicates #782", 782),
    (95665, "Thanks, closing as duplicate of https://github.com/microsoft/vscode/issues/88284.", 88284),
    (261026, "/duplicate of pinned issue https://github.com/microsoft/vscode/issues/260478", 260478),
    (182370, "/duplicate See https://github.com/microsoft/vscode/issues/182196 for workaround", 182196),
    (221792, "/duplicate I merged a community PR 2 weeks ago which should have fixed this for the next update. https://github.com/microsoft/vscode/issues/171415", 171415),
    (42455, "Dupe: https://github.com/Microsoft/vscode/issues/42459", 42459),
]


@pytest.mark.parametrize("issue, body, expected", NEWLY_RESOLVED)
def test_newly_recognised_wording(issue, body, expected):
    result = extract_original(issue, [comment("maintainer", body)])
    assert result is not None
    assert result.number == expected


def test_two_statements_last_one_wins():
    comments = [
        comment("Shamtam", "Dupe: https://github.com/Microsoft/vscode/issues/42459"),
        comment("Tyriar", "Duplicate https://github.com/Microsoft/vscode/issues/42415"),
    ]
    result = extract_original(42455, comments)
    assert result.number == 42415
    assert result.all_numbers == (42459, 42415)


@pytest.mark.parametrize(
    "body",
    [
        "/duplicate - thanks @willymiiee",
        "This is a duplicate. Unfortunately, I don't recall the exact issue number",
        "I suspect this is a duplicate of #96453",
        "Duplicate of https://github.com/microsoft/TypeScript/issues/48224",
        "Duplicate https://github.com/microsoft/vscode-copilot-release/issues/7569",
        "> Dupe of #5\n\nthanks",
        "Duplication of effort here, see #5",
    ],
)
def test_stays_unresolved(body):
    assert extract_original(1, [comment("maintainer", body)]) is None


def test_triage_bots_typed_as_user_are_ignored():
    body = "Thanks for creating this issue! Duplicate of #5"
    for login in ("vscodenpa", "vscode-triage-bot"):
        assert extract_original(9, [comment(login, body)]) is None


def test_slash_command_on_other_repo_link_is_still_dropped():
    body = "/duplicate https://github.com/microsoft/terminal/issues/1810"
    assert extract_original(88003, [comment("Tyriar", body)]) is None
