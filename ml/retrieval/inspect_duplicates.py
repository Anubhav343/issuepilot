"""Samples 20 *duplicate issues and fetches their comments and timeline, writing data/duplicate_samples.txt to read by hand.
A one-off look at how maintainers mark duplicates; the sample is seeded and the output is not used by any pipeline.
"""

import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import requests
from dotenv import load_dotenv

OWNER = "microsoft"
REPO = "vscode"
SOURCE = Path("data/raw") / f"{OWNER}__{REPO}" / "star-duplicate"
OUT_FILE = Path("data/duplicate_samples.txt")
SAMPLE_SIZE = 20
SEED = 0
BODY_CHARS = 600
COMMENT_CHARS = 400
MAX_PAGES = 3

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
if not token:
    raise SystemExit("GITHUB_TOKEN is missing. Check your .env file.")

headers = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {token}",
}


def fetch_list(url: str) -> list:
    items = []
    params = {"per_page": 100}
    for _ in range(MAX_PAGES):
        response = requests.get(url, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        items.extend(response.json())
        url = response.links.get("next", {}).get("url")
        params = None
        remaining = int(response.headers.get("X-RateLimit-Remaining", "1"))
        if remaining < 20:
            reset_at = int(response.headers["X-RateLimit-Reset"])
            time.sleep(max(0, reset_at - time.time()) + 1)
        time.sleep(0.2)
        if not url:
            break
    return items


def clip(text, limit):
    text = (text or "").replace("\r", "").strip()
    return text if len(text) <= limit else text[:limit] + " ...[cut]"


issues = []
for page_file in sorted(SOURCE.glob("page_*.json")):
    saved = json.loads(page_file.read_text(encoding="utf-8"))
    issues.extend(it for it in saved["items"] if "pull_request" not in it)
print(f"loaded {len(issues)} issues (PRs excluded) from {SOURCE}")

random.seed(SEED)
sample = random.sample(issues, SAMPLE_SIZE)

lines = []
event_types_overall = Counter()

for index, issue in enumerate(sample, start=1):
    number = issue["number"]
    base = f"https://api.github.com/repos/{OWNER}/{REPO}/issues/{number}"
    lines.append("=" * 78)
    lines.append(f"[{index}/{SAMPLE_SIZE}] #{number}  created {issue['created_at']}")
    lines.append(f"title: {issue['title']}")
    lines.append(
        f"state: {issue['state']}  state_reason: {issue.get('state_reason')}  "
        f"comments: {issue['comments']}"
    )
    lines.append("labels: " + ", ".join(label["name"] for label in issue["labels"]))
    lines.append(f"url: {issue['html_url']}")
    lines.append("--- body ---")
    lines.append(clip(issue.get("body"), BODY_CHARS))

    try:
        comments = fetch_list(base + "/comments")
        lines.append(f"--- comments ({len(comments)} fetched) ---")
        shown = comments if len(comments) <= 6 else comments[:3] + comments[-3:]
        for c in shown:
            lines.append(f"* {c['user']['login']} @ {c['created_at']}")
            lines.append("  " + clip(c.get("body"), COMMENT_CHARS).replace("\n", "\n  "))
        if len(comments) > 6:
            lines.append(f"  ... {len(comments) - 6} middle comments omitted")

        events = fetch_list(base + "/timeline")
        counts = Counter(ev.get("event", "?") for ev in events)
        event_types_overall.update(counts.keys())
        lines.append("--- timeline event types: " + ", ".join(f"{k}x{v}" for k, v in counts.items()))
        for ev in events:
            kind = ev.get("event")
            if kind in ("marked_as_duplicate", "unmarked_as_duplicate"):
                lines.append(f"  [{kind}] raw: {json.dumps(ev)[:300]}")
            elif kind == "closed":
                lines.append(
                    f"  [closed] state_reason={ev.get('state_reason')} "
                    f"commit_id={ev.get('commit_id')} at {ev.get('created_at')}"
                )
            elif kind == "cross-referenced":
                src = ev.get("source", {}).get("issue", {})
                lines.append(
                    f"  [cross-referenced] by #{src.get('number')} "
                    f"(state {src.get('state')}) {clip(src.get('title'), 80)}"
                )
            elif kind == "referenced":
                lines.append(f"  [referenced] commit {ev.get('commit_id')}")
    except Exception as exc:
        lines.append(f"!! fetch failed for #{number}: {exc}")

    print(f"done {index}/{SAMPLE_SIZE}  #{number}")

lines.append("=" * 78)
lines.append("timeline event types seen in at least one sampled issue: "
             + ", ".join(sorted(event_types_overall)))

OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
print(f"wrote {OUT_FILE}")
