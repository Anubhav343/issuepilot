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

Observations (inference, not verified by reading issues): maintainers often label bug- or feature-shaped issues as `*question`; 89% of `question` rows with a declared type declared Bug or Feature Request.

## Not yet measured

- Date range of the kept issues and split dates: [X]
- Size of `data/raw` on disk: [X] MB