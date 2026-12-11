"""Downloads the comments of every *duplicate issue into comments.jsonl, one JSON line per issue.
Resumable: issues already saved are skipped, a half-written last line is repaired, and failures are retried on the next run.
"""

import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

OWNER = "microsoft"
REPO = "vscode"
RAW = Path("data/raw") / f"{OWNER}__{REPO}"
ISSUES_DIR = RAW / "star-duplicate"
OUT_DIR = RAW / "star-duplicate-comments"
OUT_FILE = OUT_DIR / "comments.jsonl"
PRINT_EVERY = 100
MAX_TRIES = 5


def load_issue_list() -> list:
    by_number = {}
    for page_file in sorted(ISSUES_DIR.glob("page_*.json")):
        saved = json.loads(page_file.read_text(encoding="utf-8"))
        for item in saved["items"]:
            if "pull_request" not in item:
                by_number[item["number"]] = item
    return list(by_number.values())


def load_done() -> set:
    done = set()
    if not OUT_FILE.exists():
        return done
    good_lines = []
    broken = False
    for line in OUT_FILE.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            broken = True
            continue
        done.add(record["number"])
        good_lines.append(line)
    if broken:
        text = "\n".join(good_lines) + ("\n" if good_lines else "")
        OUT_FILE.write_text(text, encoding="utf-8")
        print("repaired comments.jsonl: dropped a half-written line")
    return done


def get_page(url: str, params, headers: dict):
    response = None
    for attempt in range(1, MAX_TRIES + 1):
        try:
            response = requests.get(url, headers=headers, params=params, timeout=30)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == MAX_TRIES:
                raise
            time.sleep(5 * attempt)
            continue
        if response.status_code in (403, 429):
            if "Retry-After" in response.headers:
                wait = int(response.headers["Retry-After"]) + 1
                print(f"secondary limit, waiting {wait}s")
                time.sleep(wait)
                continue
            if response.headers.get("X-RateLimit-Remaining") == "0":
                reset_at = int(response.headers["X-RateLimit-Reset"])
                wait = max(0, reset_at - time.time()) + 1
                print(f"quota empty, waiting {int(wait)}s")
                time.sleep(wait)
                continue
        if response.status_code >= 500 and attempt < MAX_TRIES:
            wait = 10 * attempt
            print(f"server error {response.status_code}, retrying in {wait}s")
            time.sleep(wait)
            continue
        return response
    return response


def respect_rate_limit(response) -> None:
    remaining = int(response.headers.get("X-RateLimit-Remaining", "1"))
    if remaining < 20:
        reset_at = int(response.headers["X-RateLimit-Reset"])
        wait = max(0, reset_at - time.time()) + 1
        print(f"rate limit nearly used, sleeping {int(wait)}s")
        time.sleep(wait)


def fetch_comments(number: int, headers: dict):
    url = f"https://api.github.com/repos/{OWNER}/{REPO}/issues/{number}/comments"
    params = {"per_page": 100}
    kept = []
    while url:
        response = get_page(url, params, headers)
        if response.status_code in (404, 410):
            return None, response.status_code
        response.raise_for_status()
        for item in response.json():
            user = item.get("user") or {}
            kept.append(
                {
                    "id": item.get("id"),
                    "user": {"login": user.get("login"), "type": user.get("type")},
                    "author_association": item.get("author_association"),
                    "created_at": item.get("created_at"),
                    "body": item.get("body"),
                }
            )
        url = response.links.get("next", {}).get("url")
        params = None
        respect_rate_limit(response)
        time.sleep(0.1)
    return kept, None


def main() -> None:
    load_dotenv()
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is missing. Check your .env file.")
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
    }

    issues = load_issue_list()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = load_done()
    todo = [issue for issue in issues if issue["number"] not in done]
    with_comments = sum(1 for issue in todo if issue.get("comments", 0) > 0)
    print(f"{len(issues)} issues, {len(done)} already saved, {len(todo)} to do")
    print(f"at least {with_comments} requests needed (issues with 0 comments need none)")

    errors = 0
    skipped = []
    mismatches = 0
    total_comments = 0
    with OUT_FILE.open("a", encoding="utf-8") as out:
        for index, issue in enumerate(todo, start=1):
            number = issue["number"]
            expected = issue.get("comments", 0)
            if expected == 0:
                record = {"number": number, "expected_comments": 0, "comments": []}
            else:
                try:
                    comments, error = fetch_comments(number, headers)
                except (requests.ConnectionError, requests.Timeout) as exc:
                    skipped.append(number)
                    print(f"skipping #{number} for now: {type(exc).__name__}")
                    continue
                except requests.HTTPError as exc:
                    status = exc.response.status_code if exc.response is not None else 0
                    if status < 500:
                        raise  # a 4xx here is a real bug, not a transient failure
                    skipped.append(number)
                    print(f"skipping #{number} for now: HTTP {status}")
                    continue
                if error is not None:
                    errors += 1
                    record = {
                        "number": number,
                        "expected_comments": expected,
                        "comments": [],
                        "error": error,
                    }
                else:
                    if len(comments) != expected:
                        mismatches += 1
                    total_comments += len(comments)
                    record = {
                        "number": number,
                        "expected_comments": expected,
                        "comments": comments,
                    }
            out.write(json.dumps(record) + "\n")
            out.flush()
            if index % PRINT_EVERY == 0:
                print(f"{index}/{len(todo)} done, last #{number}")

    print("done")
    print(f"issues written this run: {len(todo) - len(skipped)}")
    print(f"comments saved this run: {total_comments}")
    print(f"gone from GitHub (404/410): {errors}")
    print(f"fetched count differs from listed count: {mismatches}")
    print(f"skipped after retries (not saved): {len(skipped)}")
    if skipped:
        print("  first numbers:", skipped[:20])
        print("  run this script again to retry them")


if __name__ == "__main__":
    main()
