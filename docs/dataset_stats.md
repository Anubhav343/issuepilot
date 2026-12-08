# Dataset stats: microsoft/vscode, first build

Built on 2026-10-21. Numbers are a snapshot: the repo keeps growing.

## How it was produced

- Downloaded with `ml/data/download_issues.py`: four label-filtered pulls (GitHub labels: bug, feature-request, *question, *dev-question), state=all, oldest first.
- Built with `python -m ml.data.build_dataset`. Output: `data/processed/issues_labeled.jsonl` (not committed).
- Mapping: bug -> bug; feature-request -> feature; *question and *dev-question -> question (`ml/data/labels.py`).
- Label totals I read on GitHub's issue search page on 2026-10-20 (issues only): bug 46,785; feature-request 28,926; *question 6,733; *dev-question 485.

## Row accounting

| Step | Rows | Share of rows read |
| --- | --- | --- |
| Rows read (one per issue per label folder) | 83,367 | 100% |
| Dropped: repeat across folders | 123 | 0.15% |
| Dropped: pull requests | 397 | 0.48% |
| Dropped: mixed classes | 118 | 0.14% |
| Kept | 82,729 | 99.23% |

Check: 82,729 + 123 + 397 + 118 = 83,367.

## Classes kept

| Class | Issues | Share |
| --- | --- | --- |
| bug | 46,744 | 56.5% |
| feature | 28,843 | 34.9% |
| question | 7,142 | 8.6% |

An "always bug" baseline would get about 56.5% accuracy.

## Known limitations

- Only issues a maintainer labeled are included, so the model learns from already-triaged issues.
- Labels are noisy: reporters sometimes declare a different type than the triage label.

## Declared type vs triage label (2026-10-22)

Produced with `python -m ml.data.agreement_table`. The declared type is the `Type: <b>...</b>` line that VS Code's issue reporter puts at the top of the body. Only 10,942 of 82,729 kept rows (13.2%) have one.

| Class | Rows | Has declared type | Has feature_request_template header | Starts with "Testing #" |
| --- | --- | --- | --- | --- |
| bug | 46,744 | 14.9% | 1.1% | 9.1% |
| feature | 28,843 | 6.9% | 23.8% | 3.5% |
| question | 7,142 | 27.9% | 8.1% | 0.3% |

Declared type (rows) against triage label (columns):

| Declared | bug | feature | question | Agreement |
| --- | --- | --- | --- | --- |
| bug | 6,649 | 965 | 1,442 | 73.4% |
| feature request | 102 | 942 | 332 | 68.5% |
| question | 0 | 0 | 2 | 100.0% (2 rows only) |
| other (performance issue, bold variants, junk) | 221 | 71 | 216 | - |

Overall agreement on rows whose declared type maps to a class: 7,593 of 10,434 (72.8%).

## Time-based split (fixed 2026-10-22, ml/data/split_dataset.py)

Sorted by (created_at, number); oldest 70% train, next 15% val, newest 15% test.

| Split | Rows | Oldest | Newest | bug | feature | question |
|---|---|---|---|---|---|---|
| train | 57,910 | 2015-11-13 | 2023-11-16 | 30,715 (53.0%) | 21,397 (36.9%) | 5,798 (10.0%) |
| val | 12,409 | 2023-11-16 | 2025-08-23 | 7,311 (58.9%) | 4,045 (32.6%) | 1,053 (8.5%) |
| test | 12,410 | 2025-08-23 | 2026-10-21 | 8,718 (70.2%) | 3,401 (27.4%) | 291 (2.3%) |

The label mix drifts over time: question falls from 10.0% to 2.3%. Cause not yet investigated.

## Model A results (TF-IDF 1-2 grams, min_df=5, sublinear_tf, logistic regression)

Settings chosen on val only: class_weight=None, C=2.0 (val macro-F1 is flat from C=1.75 to 3.0).
Template "stripped" means only the Type line and HTML comments were removed.

| Model | Split | macro-F1 | bug F1 | feature F1 | question F1 | question precision / recall |
|---|---|---|---|---|---|---|
| Dummy (always bug) | val | 0.247 | | | | 0.000 / 0.000 |
| Model A, template kept | val | 0.780 | | | | 0.763 / 0.571 |
| Model A, stripped | val | 0.777 | 0.880 | 0.799 | 0.653 | 0.760 / 0.572 |
| Dummy (always bug) | test | 0.275 | | | | 0.000 / 0.000 |
| Model A, template kept | test | 0.716 | 0.902 | 0.776 | 0.471 | 0.479 / 0.464 |
| Model A, stripped | test | 0.712 | 0.902 | 0.776 | 0.457 | 0.454 / 0.460 |

Test was scored once (2026-10-23, ml/baseline/score_test.py). It is spent for Model A.

Val sweep (stripped text), macro-F1 by C:
- class_weight=balanced: 0.743 (C=0.3), 0.759 (1.0), 0.766 (2.0), 0.767 (3.0), 0.765 (5.0), 0.764 (7.5)
- class_weight=None: 0.747 (C=0.3), 0.772 (1.0), 0.777 (2.0), 0.776 (3.0), 0.772 (5.0), 0.771 (7.5)

Notes for reading these numbers:
- The test question score rests on 291 issues, so it is noisy (recall standard error about 0.03).
- The drop from val to test is almost entirely the question class (F1 0.653 -> 0.457); bug and feature barely moved.
- Top words match intuition (bug: broken, fails, repro; feature: allow, add, should; question: how to, can, is there). "testing" and "insiders" are VS Code specific.

## Phase 3: duplicate retrieval (2026-12-08)

Produced with `ml/retrieval/*` (see docs/decisions/0003-phase3-retrieval.md). Nothing newer than 2026-10-21T04:32:34Z.

### Duplicate ground truth

| Step | Count |
| --- | --- |
| `*duplicate` issues with no readable pointer to an original (not used) | 14,382 |
| Originals fetched because they were not in the pool (ok) | 2,140 |
| Fetched numbers dropped: pull request / gone / other repo | 15 / 11 / 4 |
| Links lost to originals that could not be used | 48 (was 4,005 before fetching) |
| Duplicate queries | 15,694 |

| Split | Duplicate queries | Non-duplicate issues |
| --- | --- | --- |
| train | 12,252 | |
| val | 2,016 | 11,406 |
| test | 1,426 | 11,748 |

Split by the query's own date using the labeled set's 70/15/15 boundaries. A query's correct answers are all older members of its duplicate chain.

### Retrieval on val (bge-small-en-v1.5, template stripped), percent at rank 1 / 5 / 20 / 50

| Measure | R@1 | R@5 | R@20 | R@50 |
| --- | --- | --- | --- | --- |
| Cluster | 38.8 | 58.1 | 69.7 | 76.5 |
| Strict (named original only) | 24.8 | 40.7 | 53.4 | 61.2 |
| Per cluster | 39.0 | 55.9 | 67.2 | 73.8 |
| Cluster, after pretrained cross-encoder on top 20 (dropped) | 33.8 | 54.1 | 69.7 | 76.5 |

### Flag precision and recall (top-1 correct and score at or above the threshold)

Val, guards on:

| Threshold | Flags | Measured precision | Recall |
| --- | --- | --- | --- |
| 0.90 | 1,141 | 39.2% | 22.2% |
| 0.93 | 557 | 58.5% | 16.2% |
| 0.95 | 435 | 70.1% | 15.1% |
| 0.97 | 346 | 74.6% | 12.8% |
| 0.99 | 261 | 86.2% | 11.2% |

Val, guards off, at 0.95: 473 flags, 68.9%, 16.2%. Test, guards on, threshold 0.95 chosen on val and scored once: 512 flags, 54.5%, 19.6%; top-1 correct for 44.4% of the 1,426 duplicate queries.

Measured precision is a floor: many real repeats were never labeled `*duplicate`. Hand audit of val flags (25 pairs per band, one reader, after the guards), share that are real duplicates:

| Score band | Flags in val | Real duplicates in sample |
| --- | --- | --- |
| 0.90 to 0.95 | 734 | about 67% |
| 0.95 to 0.98 | 144 | about 92% |
| 0.98 to 0.99 | 45 | about 96% |
| 0.99 and up | 284 | about 95% |

The flag counts in the audit table are before the guards. The audit has not been repeated on test.

