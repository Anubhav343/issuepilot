# 0005 Phase 4.2: vector search in PostgreSQL

Result: issue embeddings live in `issues.embedding` (pgvector, 384 dimensions) with an HNSW cosine index, and `find_similar` returns the older issues of the same repo closest to a given issue. On the val duplicate queries the index loses at most 0.5 points of cluster recall against exact search and flags exactly the same issues at 0.95.

1. **Setup.** pgvector extension 0.8.7 (image `pgvector/pgvector:pg17`), Python package `pgvector` 0.5.1. `issues.embedding` is `vector(384)`, nullable, because the row is created when the webhook arrives and the vector is computed afterwards. `issues.embedding_model` records which model and text setup made the vector (`BAAI/bge-small-en-v1.5+template-stripped` for the loaded data), so vectors from different setups are never compared. The extension is created in the first migration; the index has its own migration, built after the bulk load. 110,223 issues of `microsoft/vscode` were loaded from the Phase 3 `bge-stripped` run; the table, with text and indexes before the HNSW index, is 317 MB.

2. **Index.** HNSW with `vector_cosine_ops`, `m` 16, `ef_construction` 64 (pgvector's defaults, written out in the model). The build on 110,223 vectors took 60.5 seconds.

3. **Rule set before measuring.** Accept index recall against exact search of at least 0.95, aim for 0.98 to 0.99, and keep the index regardless of speed-up, because the reason for it is growth and not today's table size.

4. **Search settings.** `find_similar` uses `ef_search` 100 and `hnsw.iterative_scan = relaxed_order`, set for the current transaction only. It re-sorts the returned rows by distance, because relaxed order can return them slightly out of order. "Older" means earlier by `(created_at, number)`: GitHub times have one-second resolution, and an issue made in the same second with a lower number is older, which is the order Phase 3 used.

5. **Index against exact search**, 300 random issues, top 20, repo and date filter (the bot's query). Recall, then rows missing from the top 20, then median and 95th percentile time:

   | Search | Recall | Queries with fewer than 20 rows | Median ms | p95 ms |
   |---|---|---|---|---|
   | exact | 1.000 | 0.0% | 44.6 | 70.5 |
   | index, ef 40 | 0.769 | 48.3% | 3.2 | 4.5 |
   | index, ef 100 | 0.917 | 15.7% | 4.7 | 7.2 |
   | index, ef 200 | 0.966 | 5.7% | 7.0 | 10.7 |
   | index, ef 40, iterative | 0.980 | 0.0% | 3.7 | 8.7 |
   | index, ef 100, iterative | 0.988 | 0.0% | 5.1 | 10.8 |
   | index, ef 200, iterative | 0.992 | 0.0% | 7.5 | 12.7 |

   Without iterative scan the filtered search is unusable: the index finds its candidates first and the repo and date filter is applied afterwards. The plain nearest-neighbour search (no filter) reached recall 0.974, 0.991 and 0.995 at `ef` 40, 100 and 200. `ef` 100 with iterative scan meets the target in item 3; `ef` 40 with iterative scan already reaches 0.980.

6. **Check against Phase 3** on the 2,016 val duplicate queries and 2,000 sampled val non-duplicates, using `find_similar` itself. Percent at rank 1, 5, 20 and 50:

   | Search | Cluster recall | Strict recall |
   |---|---|---|
   | Phase 3 (NumPy) | 38.8, 58.1, 69.7, 76.5 | 24.8, 40.7, 53.4, 61.2 |
   | SQL, exact | 38.8, 58.1, 69.7, 76.5 | 24.9, 40.7, 53.4, 61.2 |
   | SQL, index (`ef` 100) | 38.7, 57.9, 69.3, 76.0 | 24.3, 40.4, 53.0, 60.8 |

   The index's top-1 equals the exact top-1, or has an equal score, for 2,004 of 2,016 duplicate queries and 1,980 of 2,000 non-duplicates. At the 0.95 flag threshold, before guards, exact search and the index flag the same 349 duplicate queries and the same 26 non-duplicates: none lost, none added. The first run of this check scored 2.7 points lower than Phase 3 because the date rule used `created_at` alone; the `(created_at, number)` rule removed the gap.

7. **Query plans** (EXPLAIN ANALYZE, repo and date filter, `ef` 100 with iterative scan). Newest issue: index scan, the filter removed 1 row, 11 ms against 127 ms exact. Middle of the history: index scan, 52 rows removed, 18 ms against 68 ms exact. One of the oldest issues (#946, about 500 older issues): index scan, 2,239 rows removed, 2,437 ms against 19 ms exact. The planner chose the index in all three, because its cost estimate does not account for how far an iterative scan walks under a selective filter.

8. **Cost by age**, median of 3 runs, `find_similar` through the index against exact search (ms), by how many issues are older:

   | Older issues | Index | Exact |
   |---|---|---|
   | 110 (0.1%) | 25.1 | 27.7 |
   | 551 (0.5%) | 84.8 | 24.0 |
   | 2,204 (2%) | 15.4 | 40.1 |
   | 5,511 (5%) | 13.9 | 26.6 |
   | 11,022 (10%) | 11.7 | 30.0 |
   | 27,555 (25%) | 9.8 | 39.4 |
   | 55,111 (50%) | 11.2 | 52.4 |
   | 99,200 (90%) | 11.0 | 76.4 |
   | 110,112 (99.9%) | 9.6 | 87.8 |

   The index is slower than exact search only for the oldest 1% of a repo's history. The bot searches for new issues, which are in the fast zone. Batch jobs over historical issues, such as evaluation runs, should use exact search; no automatic fallback was built, because nothing needs it yet.

9. **Limitations.** Recall against exact search comes from one sample of 300 issues and measures the overlap of the top 20, not whether the top 1 is correct; the Phase 3 check covers top-1 on val only, and the test split was not used. One repo was measured; with several repos the repo filter becomes more selective and the index behaviour should be re-measured. Timings come from one laptop running Docker and varied between runs (the same unfiltered query took 2.2 ms in one run and 19 ms in another), so compare numbers within a run. Flag counts are before the Phase 3 guards. The pool has no `closed_at`, so closed issues load with it empty. `hnsw.max_scan_tuples` was left at its default of 20,000 and its effect was not tested. Index size was not recorded.
