"""Builds duplicate-retrieval queries: comment records in, resolved duplicate-to-original edges, clusters, dup_queries.jsonl out.
Each query lists every older cluster member as an answer; split boundaries come from the labeled dataset so no query crosses splits.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

from ml.retrieval.duplicate_pairs import extract_original
from ml.data.split_dataset import PROCESSED, SOURCE, read_rows, split_by_time, write_rows

COMMENTS_FILE = Path("data/raw/microsoft__vscode/star-duplicate-comments/comments.jsonl")
POOL_FILE = PROCESSED / "pool.jsonl"
OUT_FILE = PROCESSED / "dup_queries.jsonl"


def read_comment_records(path):
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def resolve_edges(records, keys):
    stats = Counter()
    edges = []
    for record in records:
        stats["records"] += 1
        if "error" in record:
            stats["gone_404_410"] += 1
            continue
        number = record["number"]
        original = extract_original(number, record["comments"])
        if original is None:
            stats["unresolved"] += 1
            continue
        stats["resolved"] += 1
        if len(original.all_numbers) > 1:
            stats["resolved_with_several_statements"] += 1
        if number not in keys:
            stats["duplicate_not_in_pool"] += 1
            continue
        if original.number not in keys:
            stats["original_not_in_pool"] += 1
            continue
        if keys[original.number] > keys[number]:
            stats["original_is_newer"] += 1
        edges.append((number, original.number))
    stats["edges"] = len(edges)
    return edges, stats


def find_clusters(edges):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        parent[find(a)] = find(b)

    groups = defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    return list(groups.values())


def build_queries(edges, keys):
    strict = defaultdict(set)
    for a, b in edges:
        newer, older = (a, b) if keys[a] > keys[b] else (b, a)  # an edge can be written newer-to-older or the reverse
        strict[newer].add(older)

    rows = []
    for members in find_clusters(edges):
        ordered = sorted(members, key=lambda n: keys[n])
        for i in range(1, len(ordered)):
            query = ordered[i]
            rows.append(
                {
                    "query": query,
                    "created_at": keys[query][0],
                    "answers": ordered[:i],
                    "strict_answers": sorted(strict[query], key=lambda n: keys[n]),
                    "cluster_size": len(ordered),
                }
            )
    rows.sort(key=lambda r: (r["created_at"], r["query"]))
    return rows


def assign_split(key, val_start, test_start):
    if key >= test_start:
        return "test"
    if key >= val_start:
        return "val"
    return "train"


def split_starts(labeled_rows):
    _, val, test = split_by_time(labeled_rows)
    return (val[0]["created_at"], val[0]["number"]), (test[0]["created_at"], test[0]["number"])


def main():
    for path in (COMMENTS_FILE, POOL_FILE, SOURCE):
        if not path.exists():
            raise SystemExit(f"{path} not found")

    pool = read_rows(POOL_FILE)
    keys = {r["number"]: (r["created_at"], r["number"]) for r in pool}
    flagged = {r["number"] for r in pool if r["is_duplicate"]}

    records = read_comment_records(COMMENTS_FILE)
    seen = {r["number"] for r in records}
    edges, stats = resolve_edges(records, keys)
    queries = build_queries(edges, keys)

    val_start, test_start = split_starts(read_rows(SOURCE))
    for row in queries:
        row["split"] = assign_split((row["created_at"], row["query"]), val_start, test_start)
    write_rows(OUT_FILE, queries)

    clusters = find_clusters(edges)
    sizes = Counter(len(c) for c in clusters)
    print(f"{'duplicate issues in pool':<34}{len(flagged):>8,}")
    print(f"{'  with a comments record':<34}{len(flagged & seen):>8,}")
    print(f"{'  missing a comments record':<34}{len(flagged - seen):>8,}   <- should be 0")
    for key in (
        "records",
        "gone_404_410",
        "unresolved",
        "resolved",
        "resolved_with_several_statements",
        "duplicate_not_in_pool",
        "original_not_in_pool",
        "original_is_newer",
        "edges",
    ):
        print(f"{key:<34}{stats[key]:>8,}")
    print(f"{'clusters':<34}{len(clusters):>8,}")
    print(f"{'  of size 2':<34}{sizes[2]:>8,}")
    print(f"{'  of size 3 or more':<34}{sum(v for k, v in sizes.items() if k >= 3):>8,}   (largest: {max(sizes) if sizes else 0})")
    print(f"{'queries':<34}{len(queries):>8,}")
    extra = sum(1 for r in queries if len(r['answers']) > len(r['strict_answers']))
    print(f"{'  queries with extra cluster answers':<34}{extra:>8,}")
    for name in ("train", "val", "test"):
        part = [r for r in queries if r["split"] == name]
        if part:
            print(f"{'  ' + name:<34}{len(part):>8,}   ({part[0]['created_at'][:10]} .. {part[-1]['created_at'][:10]})")
        else:
            print(f"  {name}: 0")
    print("saved:", OUT_FILE)


if __name__ == "__main__":
    main()
