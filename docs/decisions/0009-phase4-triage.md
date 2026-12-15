# 0009 Phase 4.6: triage in dry-run

Result: when a new issue arrives, the worker now stores it, embeds it, predicts a label, finds similar older issues, decides what the bot would do, and records that plan as `bot_actions` rows with `dry_run = true`. Nothing is sent to GitHub. A manual check on the sandbox repository processed 6 issues; labels and one duplicate comment were recorded, and the issues on GitHub stayed untouched. Posting for real comes in 4.7.

1. **Shape.** Four stages, each with its own tests. `services/triage/decide.py` holds the rules and does no I/O. `services/triage/models.py` wraps the two models. `services/triage/store.py` writes the issue, the prediction and the candidates. `services/triage/handler.py` ties them together and records the plan. `services/worker/run.py` builds the models once and passes `TriageHandler` to the worker.

2. **Decision rules.** A duplicate comment is planned only when the closest older issue has similarity of at least the repository's `duplicate_threshold` (0.95, decided in Phase 3) and the Phase 3 guards (`veto_reason`) do not veto the pair. A label is planned only when the top class reaches `repos.label_threshold`; a NULL threshold means labels are off. The only plans are a comment and a label. Nothing in the code can close, edit or delete an issue.

3. **Label cutoff 0.8, chosen on validation.** The 0.95 above is a similarity between two issues and says nothing about the label model's confidence, so the cutoff was measured separately. `ml/eval/label_precision.py` scored the champion (Model A) on the 12,409 validation issues. At 0.7 it labels 76.7% of issues and is right 90.8% of the time; at 0.8, 61.5% and 93.2%; at 0.9, 39.2% and 95.4%. At 0.8 the three classes are within a few points of each other (bug 0.939, feature 0.919, question 0.942 on 241 issues), so one cutoff serves all of them. 0.8 was chosen for roughly 14 correct labels in 15. The test set was not used. It is stored per repository in `repos.label_threshold`; the sandbox repository has 0.8.

4. **Models.** `Embedder` uses `BAAI/bge-small-en-v1.5` with the template stripped and normalized vectors, the same recipe as the 110,223 stored vectors, and saves the label `BAAI/bge-small-en-v1.5+template-stripped`. `Labeler` loads `models:/issuepilot-labeler@champion` through MLflow (`MLFLOW_TRACKING_URI`, `sqlite:///mlflow.db` locally) and records the model version with every prediction. Both load once when the worker starts; a load failure stops the worker instead of running without a model. Tests use fakes, so they need no model files.

5. **Storing.** The issue is written with `INSERT ... ON CONFLICT (repo_id, number) DO UPDATE`, which relies on the unique pair and makes a second delivery an update. The update leaves `state` alone. NUL characters are removed from title and body, and a null body stays null. The vector is computed before the write so one statement saves text and vector. A payload from an unregistered repository, or without an issue number, raises `PermanentError` and goes straight to `failed_jobs`.

6. **Repeating safely.** A rerun replaces its own prediction rows (same issue, model name and version) and its own candidate rows. A `bot_actions` row is written at most once per delivery and action type. The Redis marker from 4.4 stops a second event for the same issue before the handler runs.

7. **Safety switches.** If `kill_switch` is on, the issue, vector and prediction are still saved but no action is recorded. A comment is skipped when the repository already has `max_comments_per_hour` comment rows in the last hour; dry-run rows count, so a dry run behaves like live mode would. A repository in `live` mode is still recorded as dry-run, with a warning in the log, because no posting code exists yet. `dry_run` is always true in this phase.

8. **Transaction.** The handler uses the session the event already belongs to, so all its writes sit in the worker's single transaction. An error rolls everything back and the job is retried; a test covers an error after the issue is stored.

9. **Manual check.** Registered `issuepilot-sandbox` with one SQL insert, ran the receiver and the worker, and sent 6 real sandbox issues as signed `opened` events, oldest first. All 6 events became `processed` and `failed_jobs` stayed empty. All 6 issues have a vector and one prediction. Labels were recorded for the five issues at or above 0.8 (#1, #2, #3, #5, #6); #4 ("How do I export my data to CSV?", 0.77) got none. Issue #6, a reworded copy of #3, got "Possible duplicate of #3" at similarity 0.9536. No other issue got a comment, and no label or comment appeared on GitHub.

10. **Limitations.**
    - A reworded duplicate is missed. Issue #2 describes the same crash as #1 in different words, scored 0.8804 and got no comment. At 0.95 the bot catches near-copies, not paraphrases; the threshold favours few wrong comments over many found duplicates.
    - Only the closest older issue is considered.
    - The label cutoff comes from one model's validation scores on noisy maintainer labels; it is an estimate, and one cutoff is shared by all three classes.
    - Real GitHub deliveries have not been tested; the sandbox events were built by hand from real issue data because the app's webhooks are off until 4.7.
    - Nothing has been posted to GitHub, so the Issues write permission and the real label names are untested.
    - A crash after the 4.4 marker is set can leave an event unprocessed (at most once on that path), a trade-off recorded in 0007.
    - Models are loaded in the worker process only; changing the champion alias needs a worker restart.
