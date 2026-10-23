# 0001 Phase 1 baseline decisions (2026-10-23)

- **Time-based 70/15/15 split, fixed once.** Mirrors deployment (the bot sees issues newer than its training
  data) and avoids leaking same-period near-duplicates. Cost: lower, more honest scores and visible drift.
- **Test is scored once per model.** Settings are chosen on val only, and a guard in score_test.py refuses to re-run.
- **Model A uses no class weights, C=2.0.** Beat balanced weights on val macro-F1; the C plateau runs 1.75 to 3.0.
- **Template text: both variants reported.** Kept vs stripped differ by about 0.003 on val and 0.004 on test,
  within noise. The stripped variant removes only the Type line and HTML comments.Ultimately, only the kept 
  variant wil be used further.
- **Primary metric is macro-F1,** because accuracy would reward the always-bug dummy (0.589 on val).