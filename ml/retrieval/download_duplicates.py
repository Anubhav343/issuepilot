"""Downloads microsoft/vscode issues labeled *duplicate into data/raw, one JSON file per page, oldest first.
Stops at the cutoff timestamp so no newer issue enters the dataset; cached pages make a rerun resume.
"""

import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

OWNER = "microsoft"
REPO = "vscode"
GITHUB_LABEL = "*duplicate"
FOLDER_NAME = "star-duplicate"
CUTOFF = "2026-10-21T04:32:34Z"
MAX_PAGES = 1000

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
if not token:
    raise SystemExit("GITHUB_TOKEN is missing. Check your .env file.")

headers = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {token}",
}
base_url = f"https://api.github.com/repos/{OWNER}/{REPO}/issues"

out_dir = Path("data/raw") / f"{OWNER}__{REPO}" / FOLDER_NAME
out_dir.mkdir(parents=True, exist_ok=True)

next_url = base_url
params = {
    "labels": GITHUB_LABEL,
    "state": "all",
    "per_page": 100,
    "sort": "created",
    "direction": "asc",
}

total_kept = 0
total_prs = 0
latest_created = ""

for page_number in range(1, MAX_PAGES + 1):
    page_file = out_dir / f"page_{page_number:04d}.json"

    if page_file.exists():
        saved = json.loads(page_file.read_text(encoding="utf-8"))
        items = saved["items"]
        next_url = saved["next_url"]
        params = None  # next_url already carries the query string
        print("cached  ", FOLDER_NAME, page_number)
    else:
        for attempt in range(5):
            response = requests.get(next_url, headers=headers, params=params, timeout=30)
            if response.status_code in (403, 429) and "Retry-After" in response.headers:
                wait = int(response.headers["Retry-After"]) + 1
                print(f"secondary limit, waiting {wait}s")
                time.sleep(wait)
                continue
            break
        response.raise_for_status()

        items = response.json()
        next_url = response.links.get("next", {}).get("url")

        kept = [it for it in items if it["created_at"] <= CUTOFF]
        if len(kept) < len(items):  # pages are oldest first, so the first newer issue ends the download
            items = kept
            next_url = None

        saved = {"items": items, "next_url": next_url}
        page_file.write_text(json.dumps(saved), encoding="utf-8")
        params = None

        pr_count = sum(1 for item in items if "pull_request" in item)
        print("fetched ", FOLDER_NAME, page_number, "items:", len(items), "PRs:", pr_count)

        remaining = int(response.headers.get("X-RateLimit-Remaining", "1"))
        if remaining < 20:
            reset_at = int(response.headers["X-RateLimit-Reset"])
            time.sleep(max(0, reset_at - time.time()) + 1)

        time.sleep(0.1)

    total_kept += len(items)
    total_prs += sum(1 for item in items if "pull_request" in item)
    if items:
        latest_created = max(latest_created, max(it["created_at"] for it in items))

    if not next_url:
        break

print("done")
print(f"issues kept: {total_kept} (of which PRs: {total_prs})")
print(f"latest created_at kept: {latest_created} (cutoff {CUTOFF})")
