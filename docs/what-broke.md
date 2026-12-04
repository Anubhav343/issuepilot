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
