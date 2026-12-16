"""Counts mentions of the *duplicate label in the local raw data and compares them with GitHub's search count.
Takes an optional folder and repo as arguments; a failed GitHub call is reported, not fatal.
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

LABEL = "*duplicate"


def github_count(repo: str) -> int:
    query = f'repo:{repo} is:issue label:"{LABEL}"'
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": query, "per_page": 1}
    )
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "issuepilot"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as resp:
        return json.load(resp)["total_count"]


def local_count(folder: Path) -> tuple[int, int]:
    files_with_hit = 0
    total_hits = 0
    for path in folder.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits = text.count(LABEL)
        if hits:
            files_with_hit += 1
            total_hits += hits
    return files_with_hit, total_hits


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/raw")
    repo = sys.argv[2] if len(sys.argv) > 2 else "microsoft/vscode"

    if folder.exists():
        files, hits = local_count(folder)
        print(f"Local ({folder}): {hits} mentions of {LABEL!r} across {files} files")
    else:
        print(f"Local folder {folder} not found; pass the right path as argument 1")

    try:
        print(f"GitHub ({repo}): {github_count(repo)} issues labelled {LABEL!r}")
    except Exception as exc:
        print(f"GitHub count failed: {exc}")
