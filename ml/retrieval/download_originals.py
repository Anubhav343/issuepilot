"""Fetches the originals that duplicate comments name but the pool lacks, one JSON line each in originals.jsonl.
Needs GITHUB_TOKEN; safe to stop and rerun, and issues from other repos, pull requests and post-cutoff issues are recorded but unusable.
"""

import json
import os
import time
from collections import Counter
from pathlib import Path

import requests
from dotenv import load_dotenv

from ml.data.split_dataset import read_rows
from ml.retrieval.download_duplicate_comments import get_page, respect_rate_limit
from ml.retrieval.duplicate_pairs import extract_original
from ml.retrieval.pairs import COMMENTS_FILE, POOL_FILE, read_comment_records

OWNER = "microsoft"
REPO = "vscode"
OUT_DIR = Path("data/raw") / f"{OWNER}__{REPO}" / "duplicate-originals"
OUT_FILE = OUT_DIR / "originals.jsonl"
CUTOFF = "2026-10-21T04:32:34Z"
PRINT_EVERY = 100


def missing_numbers(records, pool_numbers):
    wanted = set()
    for record in records:
        if "error" in record:
            continue
        original = extract_original(record["number"], record["comments"])
        if original is not None and original.number not in pool_numbers:
            wanted.add(original.number)
    return sorted(wanted)


def classify_issue(number, item, cutoff=CUTOFF):
    repository = (item.get("repository_url") or "").lower()
    if not repository.endswith(f"/{OWNER}/{REPO}"):
        return {"number": number, "status": "other_repo"}
    if "pull_request" in item:
        return {"number": number, "status": "pull_request"}
    if item["created_at"] > cutoff:
        return {"number": number, "status": "after_cutoff"}
    return {
        "number": number,
        "status": "ok",
        "title": item.get("title") or "",
        "body": item.get("body") or "",
        "created_at": item["created_at"],
        "state": item["state"],
        "labels": [label["name"] for label in item.get("labels", [])],
    }


def read_done(path):
    done = set()
    if not path.exists():
        return done
    good_lines = []
    broken = False
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            broken = True
            continue
        done.add(record["number"])
        good_lines.append(line)
    if broken:
        path.write_text("\n".join(good_lines) + ("\n" if good_lines else ""), encoding="utf-8")
        print("repaired originals.jsonl: dropped a half-written line")
    return done


def fetch_issue(number, headers):
    url = f"https://api.github.com/repos/{OWNER}/{REPO}/issues/{number}"
    response = get_page(url, None, headers)
    if response.status_code in (404, 410):
        return {"number": number, "status": "gone"}
    response.raise_for_status()
    record = classify_issue(number, response.json())
    respect_rate_limit(response)
    time.sleep(0.1)
    return record


def print_summary(path, skipped):
    statuses = Counter()
    labels = Counter()
    unlabeled = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        statuses[record["status"]] += 1
        if record["status"] == "ok":
            if record["labels"]:
                labels.update(record["labels"])
            else:
                unlabeled += 1
    print("\nall saved originals, by outcome:")
    for status, count in statuses.most_common():
        print(f"  {status:<14}{count:>7,}")
    print(f"usable originals with no label at all: {unlabeled:,}")
    print("most common labels on usable originals:")
    for name, count in labels.most_common(15):
        print(f"  {count:>7,}  {name}")
    print(f"skipped after retries (not saved): {len(skipped)}")
    if skipped:
        print("  first numbers:", skipped[:20])
        print("  run this script again to retry them")


def main():
    load_dotenv()
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is missing. Check your .env file.")
    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}"}

    pool_numbers = {row["number"] for row in read_rows(POOL_FILE)}
    wanted = missing_numbers(read_comment_records(COMMENTS_FILE), pool_numbers)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = read_done(OUT_FILE)
    todo = [n for n in wanted if n not in done]
    print(f"{len(wanted)} originals are missing from the pool, {len(done)} already saved, {len(todo)} to fetch")

    skipped = []
    with OUT_FILE.open("a", encoding="utf-8") as out:
        for index, number in enumerate(todo, start=1):
            try:
                record = fetch_issue(number, headers)
            except (requests.ConnectionError, requests.Timeout) as exc:
                skipped.append(number)
                print(f"skipping #{number} for now: {type(exc).__name__}")
                continue
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status < 500:
                    raise
                skipped.append(number)
                print(f"skipping #{number} for now: HTTP {status}")
                continue
            out.write(json.dumps(record) + "\n")
            out.flush()
            if index % PRINT_EVERY == 0:
                print(f"{index}/{len(todo)} done, last #{number}")

    print("done")
    if OUT_FILE.exists():
        print_summary(OUT_FILE, skipped)


if __name__ == "__main__":
    main()
