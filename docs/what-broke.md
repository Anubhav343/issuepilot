# What broke

## 1. ml/data was silently ignored by git (2026-10-20)

**What I saw:** The commit listed 7 files when I expected 8, and git status said "clean".

**Cause:** I wrote data/ in .gitignore instead of /data/. Without the leading slash, git ignores every directory named as data at any depth.

**Fix:** I changed data/ to /data/. The leading slash now ensures that only the top level directory gets ignored. 

**How I'll notice sooner:** Always check git ls-files for the file names that you are expecting to be tracked.


## Class weights lowered the score instead of raising it (2026-10-23)
Expected `class_weight="balanced"` to help the rare question class. On val it lowered macro-F1 at every C
(for example 0.759 vs 0.772 at C=1.0). It made the model over-predict question: precision 0.53, recall 0.77,
with hundreds of real bugs labelled question. Fix: dropped class weights, which gave question precision 0.76
and recall 0.57. Lesson: test a standard remedy, don't assume it works.

## Question class collapsed on the newest data (2026-10-23)
Val macro-F1 was 0.777 but test was 0.712. Almost all of the drop came from question (F1 0.653 -> 0.457).
Question is 10.0% of train, 8.5% of val, and only 291 rows (2.3%) of test, so the same number of false
positives wrecks precision. Cause of the drift not yet known (labelling change or changing wording).
Decision: report test as the result, state the caveat, do not tune on test. Lesson: a time-based split exposed
drift that a random split would have hidden.
