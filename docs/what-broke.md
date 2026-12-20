# What broke

## Phase 1

## Class weights lowered the score instead of raising it (2026-10-23)
Expected `class_weight="balanced"` to help the rare question class. On val it lowered macro-F1 at every C
(for example 0.759 vs 0.772 at C=1.0). It made the model over-predict question: precision 0.53, recall 0.77,
with hundreds of real bugs labelled question. Fix: dropped class weights, which gave question precision 0.76
and recall 0.57. Lesson: test a standard remedy, don't assume it works.


## Phase 2

**A and B were not trained on the same text.** Noticed by the developer while building the serving wrapper, after B was frozen and before test scoring.
Model A uses clean_text (links, code blocks, whitespace); B was given raw title and body. Neither the
plan nor the code review caught it. Not retrained: the comparison was reported as two pipelines (see
decision 0002), and a cleaned-input B is a follow-up


## Phase 3

**The retrieval pool was missing the originals.** The first pool held only labeled issues and `*duplicate` issues, but maintainers often point at an issue with neither label (for example `info-needed` or no label). About 27% of the named originals were absent, so those duplicates could not be scored. Fixed by fetching the 2,140 missing originals; the links lost to missing originals fell from 4,005 to 48.

**Measured precision understates the real figure.** On val, flags at 0.95 or higher measure 70.1% precision, while a hand audit found about 94% of those flags are real duplicates. Labels were never meant to mark every repeat. Use the audit when judging flag quality, and treat measured precision as a floor.

**A pretrained reranker made ranking worse (2026-12-08).** Expected the cross-encoder to lift R@1, given 37.7 points of headroom between R@1 and R@50. On val it lowered cluster R@1 from 38.8 to 33.8. The model was trained on web search queries and passages, not on issue pairs. Lesson: headroom is a ceiling, not a forecast; try the cheap version before building the expensive one.


## Phase 4

**The filtered index search returned too few rows (2026-12-11).** Expected the HNSW index to give the same top 20 as exact search under the repo and date filter. At `ef_search` 40, 48.3% of searches returned fewer than 20 rows and recall was 0.769; at 200, 5.7% were still short. The index picks its candidates first and the filter removes some afterwards. Fix: `hnsw.iterative_scan = relaxed_order` in `find_similar`, which gave full results and recall 0.980 to 0.992. Lesson: measure the query the product runs, not a plain nearest-neighbour search.

**The SQL search scored 2.7 points below Phase 3 (2026-12-11).** Exact SQL gave cluster R@1 36.1 against 38.8 from the NumPy search. The SQL rule for "older" used `created_at` alone, and GitHub times have one-second resolution, so issues made in the same second were never candidates for each other. Fix: compare `(created_at, number)`, the order Phase 3 used; exact SQL then matched Phase 3 (38.8). Lesson: check a new implementation against the stored results of the old one before trusting it.

**The index was far slower than exact search for the oldest issues (2026-12-11).** For one of the oldest issues (#946), the filtered index search took 2,437 ms against 19 ms exact, because the iterative scan walked past 2,239 newer neighbours. Across ages the index was slower only for the oldest 1% of the history. Not fixed: the bot searches for new issues, and historical batch jobs should use exact search (decision 0005).

## Phase 7

**The first resource limits were about three times too high (2026-12-19).** The worker's limit was guessed at 1536 Mi, the api's at 256 Mi and redis at 128 Mi. Reading each pod's cgroup at idle gave peaks of 502, 74 and 11 MiB. Fix: limits of roughly twice the idle peak, with Postgres left at its guess because it was measured on an empty database. Lesson: measure the idle figure first, and treat it as a floor, because worker memory under load was not measured.
