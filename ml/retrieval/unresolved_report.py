"""Reports how many duplicate issues the original-extraction rules resolve per year, and why the rest do not.
Writes a seeded sample of unresolved issues to data/unresolved_samples.txt to read by hand.
"""

import random
from collections import Counter, defaultdict
from pathlib import Path

from ml.data.split_dataset import PROCESSED, read_rows
from ml.retrieval.duplicate_pairs import _is_bot as is_bot
from ml.retrieval.duplicate_pairs import extract_original
from ml.retrieval.pairs import COMMENTS_FILE, POOL_FILE, read_comment_records

OUT_FILE = Path("data/unresolved_samples.txt")
SAMPLE_SIZE = 35
SHOWN_COMMENTS = 4
CLIP = 300


def yearly_table(records, created_at, pool_numbers):
    table = defaultdict(Counter)
    for record in records:
        if "error" in record:
            continue
        year = created_at[record["number"]][:4]
        table[year]["total"] += 1
        original = extract_original(record["number"], record["comments"])
        if original is not None:
            table[year]["resolved"] += 1
            if original.number in pool_numbers:
                table[year]["original_in_pool"] += 1
    return table


def why_unresolved(comments):
    if not comments:
        return "no comments at all"
    mentions = [("duplicate" in (c.get("body") or "").lower(), is_bot(c)) for c in comments]
    if any(hit and bot for hit, bot in mentions):
        return "a bot comment mentions 'duplicate'"
    if any(hit and not bot for hit, bot in mentions):
        return "a person mentions 'duplicate' (rule did not match)"
    return "comments never mention 'duplicate'"


def clip(text, limit):
    text = (text or "").replace("\r", "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + " ...[cut]"


def main():
    pool = read_rows(POOL_FILE)
    created_at = {r["number"]: r["created_at"] for r in pool}
    title = {r["number"]: r["title"] for r in pool}
    pool_numbers = set(created_at)
    records = [r for r in read_comment_records(COMMENTS_FILE) if "error" not in r]

    table = yearly_table(records, created_at, pool_numbers)
    print(f"{'year':<6}{'duplicates':>11}{'resolved':>10}{'%':>6}{'orig in pool':>14}{'%':>6}")
    for year in sorted(table):
        row = table[year]
        resolved_share = row["resolved"] / row["total"]
        in_pool_share = row["original_in_pool"] / row["resolved"] if row["resolved"] else 0
        print(f"{year:<6}{row['total']:>11,}{row['resolved']:>10,}{resolved_share:>6.0%}"
              f"{row['original_in_pool']:>14,}{in_pool_share:>6.0%}")

    unresolved = [r for r in records if extract_original(r["number"], r["comments"]) is None]
    reasons = Counter(why_unresolved(r["comments"]) for r in unresolved)
    print(f"\nunresolved: {len(unresolved):,}")
    for reason, count in reasons.most_common():
        print(f"  {count:>7,}  {reason}")

    random.seed(0)
    sample = random.sample(unresolved, min(SAMPLE_SIZE, len(unresolved)))
    lines = []
    for r in sample:
        n = r["number"]
        lines.append("=" * 70)
        lines.append(f"#{n}  created {created_at[n]}  comments: {len(r['comments'])}")
        lines.append(f"title: {title[n]}")
        lines.append(f"reason: {why_unresolved(r['comments'])}")
        for c in r["comments"][-SHOWN_COMMENTS:]:
            user = c.get("user") or {}
            lines.append(f"  * {user.get('login')} ({user.get('type')}): {clip(c.get('body'), CLIP)}")
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print("saved:", OUT_FILE)


if __name__ == "__main__":
    main()
