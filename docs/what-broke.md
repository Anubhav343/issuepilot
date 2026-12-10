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



