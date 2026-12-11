"""Downloads microsoft/vscode issues for four labels into data/raw, one JSON file per page.
Pages are cached with their next_url, so a rerun resumes where it stopped; it sleeps when the rate limit runs low.
"""

import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

OWNER = "microsoft"
REPO = "vscode"
LABELS = {
    "bug": "bug",
    "feature-request": "feature-request",
    "*question": "star-question",
    "*dev-question": "star-dev-question",
}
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

for github_label, folder_name in LABELS.items():
    out_dir = Path("data/raw") / f"{OWNER}__{REPO}" / folder_name
    out_dir.mkdir(parents=True, exist_ok=True)

    next_url = base_url
    params = {
        "labels": github_label,
        "state": "all",
        "per_page": 100,
        "sort": "created",
        "direction": "asc",
    }

    for page_number in range(1, MAX_PAGES + 1):
        page_file = out_dir / f"page_{page_number:04d}.json"

        if page_file.exists():
            saved = json.loads(page_file.read_text(encoding="utf-8"))
            next_url = saved["next_url"]
            params = None  # next_url already carries the query string
            print("cached  ", folder_name, page_number)
        else:
            response = requests.get(
                next_url,
                headers=headers,
                params=params,
                timeout=30,
            )
            response.raise_for_status()
            items = response.json()
            next_url = response.links.get("next", {}).get("url")
            saved = {"items": items, "next_url": next_url}
            page_file.write_text(json.dumps(saved), encoding="utf-8")
            params = None

            pr_count = sum(1 for item in items if "pull_request" in item)
            print("fetched ", folder_name, page_number, "items:", len(items), "PRs:", pr_count)

            remaining = int(response.headers.get("X-RateLimit-Remaining", "1"))
            if remaining < 20:
                reset_at = int(response.headers["X-RateLimit-Reset"])
                time.sleep(max(0, reset_at - time.time()) + 1)

            time.sleep(0.1)

        if not next_url:
            break

print("done")
