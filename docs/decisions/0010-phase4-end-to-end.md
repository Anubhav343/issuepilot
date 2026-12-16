# 0010 Phase 4.7: end to end, live on the sandbox

Result: a real issue opened on the sandbox repository now travels from GitHub's own webhook through a forwarding address, the receiver, the Redis queue and the worker to the triage handler, and the bot answers on GitHub with a real label and, for a near-copy of an earlier issue, a real comment. Four manual checks on `issuepilot-sandbox` behaved as intended: a label was posted, a duplicate comment was posted, a redelivered event posted nothing new, and the kill switch stopped all posting. Only the sandbox repository is in live mode.

1. **Writing to GitHub.** `GitHubApp.post_comment` calls `POST /repos/{repo}/issues/{number}/comments` and returns the comment's id and URL. `GitHubApp.add_labels` calls `POST /repos/{repo}/issues/{number}/labels`, which appends to the issue's labels and returns them. Both use the installation token and the single retry on a 401 from 4.5. GitHub's documentation does not say what happens when a label name does not exist, so the code does not rely on that; the bot never creates labels.

2. **Label names.** The model's classes stay `bug`, `feature` and `question` everywhere (predictions, dry-run rows, metrics). `services/triage/labels.py` maps them to GitHub names only at posting time: `feature` is posted as `enhancement`, the name GitHub gives new repositories. A live row records both the class (`label`) and the name posted (`github_label`). The map is one global dict, not per repository.

3. **Live handler.** The decision rules and the 4.6 switches are unchanged. In live mode the handler posts, writes the `bot_actions` row with `dry_run = false` (and the comment's id in `github_object_id`, plus its `html_url`), and commits immediately. A posted comment cannot be rolled back, so the row recording it must be saved at once. The commit is the worker's whole transaction, not a separate one, so it also saves the issue, prediction and candidates written so far. That is safe because those writes repeat harmlessly on a retry. It cannot be isolated, because the `bot_actions` row points at the issue row and a separate connection cannot see an uncommitted issue.

4. **Failure handling.** A 404, 410 or 422 from GitHub becomes `PermanentError` (the request itself is wrong) and the event goes to `failed_jobs`. Any other error propagates and the worker retries with its 30 s and 120 s backoff. Because each action is committed after it is posted, a retry skips what was already sent: if the label was posted and the comment failed, the retry posts only the comment. A live repository with no installation id, or a worker built without a GitHub client, raises `PermanentError` before anything is posted. The worker builds the GitHub client at start-up, so missing GitHub settings stop it immediately.

5. **Safety switches.** The kill switch records and posts nothing. The hourly comment cap counts comment rows for the repository in the last hour, live and dry-run alike, and blocks the comment but not the label. A repository in `dry_run` mode never calls GitHub. Live mode is switched on per repository row, and only the sandbox row has it.

6. **Real webhooks.** The app's webhook is switched on with a smee.io channel as its URL and subscribed to the Issues event, with the secret entered in the app settings (the same value as `GITHUB_WEBHOOK_SECRET`). A `smee` client forwards the channel to `/webhooks/github` on the local receiver. The receiver still verifies the HMAC signature on every request, which matters because a smee channel is not authenticated and accepts posts from anyone who knows its address.

7. **The bot cannot trigger itself.** Adding a label makes GitHub send an `issues` event with action `labeled`. The receiver stores it and the worker skips it, because only `opened` events reach the handler.

8. **Manual checks.** On `issuepilot-sandbox`, with the repository in live mode: a new bug report received a label on GitHub; a near-copy of an earlier issue received a "Possible duplicate of #N" comment; redelivering an event from the app's Advanced tab posted nothing new; with `kill_switch` on, a new issue received nothing, and posting resumed after it was switched off. The `bot_actions` rows for the live actions have `dry_run = false`.

9. **Limitations.**
    - Reworded duplicates are still missed at the 0.95 threshold (see 0009); the bot catches near-copies.
    - Events only arrive while this laptop, the receiver, the worker and the smee client are all running; nothing is hosted.
    - A smee channel is readable by anyone who knows its address. That is acceptable only because the sandbox repository is throwaway; it is not a production setup.
    - If the worker dies between GitHub accepting a post and the commit, the post stands without a row, and the 4.4 marker stops a rerun (at most once, see 0007).
    - GitHub's secondary rate limit is only guarded by the hourly cap; there is no backoff that reads GitHub's rate-limit headers.
    - The label map is global, the comment text is fixed English, and the bot cannot edit or remove its own comments or labels.
    - The repository list from 4.5 is the first page only, and installation tokens are cached per process.
    - No feedback is collected yet; that is Phase 5.
