# 0006 Phase 4.3: webhook intake

Result: `POST /webhooks/github` accepts a GitHub delivery only when its signature matches, stores it once in `webhook_events` with status `received`, and answers well inside GitHub's 10-second limit. A repeated delivery id is acknowledged and not stored a second time. Nothing is processed yet; the queue and worker come in 4.4.

1. **Setup.** FastAPI 0.151.0, uvicorn 0.54.0 and httpx 0.29.0 (used by the test client), pinned in `requirements.txt`. The secret is read from `GITHUB_WEBHOOK_SECRET` through `webhook_secret()` in `services/common/config.py`; the app refuses to start with an empty secret. Start command: `uvicorn services.webhook.app:create_app --factory`.

2. **Signature.** GitHub sends `X-Hub-Signature-256` as `sha256=` plus the HMAC-SHA256 hex digest of the raw request body. `is_valid` recomputes it over the exact bytes received and compares with `hmac.compare_digest`, so the comparison time does not depend on how many characters match. The check runs before the body is parsed and before anything is written. The legacy SHA-1 header is ignored.

3. **Raw bytes, not parsed JSON.** The digest is computed over `await request.body()`. Parsing the JSON and serialising it again changes spacing and key order and produces a different digest, so a test signs a re-serialised body and expects rejection.

4. **Response codes.**

   | Case | Status |
   |---|---|
   | Signature missing, malformed or wrong | 401 |
   | `X-GitHub-Delivery` or `X-GitHub-Event` missing | 400 |
   | Body is not valid JSON, or not a JSON object | 400 |
   | `ping` event | 200, not stored |
   | New delivery | 202, `{"status": "accepted"}` |
   | Delivery id already stored | 200, `{"status": "duplicate"}` |

5. **Idempotency.** `INSERT ... ON CONFLICT (delivery_id) DO NOTHING RETURNING id`, using the unique constraint on `webhook_events.delivery_id` from 4.1. The database decides which of two simultaneous deliveries is first, so no read-then-write check is needed. A redelivery from GitHub keeps the same delivery id, so it lands in the duplicate branch.

6. **What is stored.** Every verified event except `ping` is stored, not only `issues`, so 4.4 can decide what to skip and mark it `skipped`. The row holds the delivery id, event type, the full payload as JSONB and `repo_id`, which is looked up from `payload["repository"]["id"]` and left NULL when the repository is not in the `repos` table. The write runs in a thread pool because the database driver is synchronous.

7. **JSONB and NUL.** PostgreSQL JSONB cannot hold the NUL character. The escape sequence `\u0000` is removed from the raw body before parsing, after the signature check. This changes the stored payload for such a delivery, which is acceptable because the text is only used for triage.

8. **Tests.** 5 tests for the signature (valid, edited body, wrong secret, missing or malformed header, re-serialised JSON) and 14 for the app, run against the rolled-back test connection: new delivery stored, same delivery twice gives one row, wrong, missing and tampered signature rejected, missing headers, malformed and non-object JSON, ping not stored, unknown and known repo, non-issues event stored, NUL stripped, empty secret refused. Full suite: 266 passed. A manual check against the dev database with a throwaway secret returned 202, 200 and 401 for a new delivery, the same delivery again, and a changed body with the old signature.

9. **Limitations.** Only local requests were tested; no real GitHub delivery has reached the endpoint, because the app has no public address yet. The body size is not capped in the app (GitHub caps payloads at 25 MB); a proxy in front should enforce a limit. Response time was not measured. A delivery that fails with a server error is not retried automatically and has to be redelivered by hand. There is one secret and no rotation. The row status stays `received` until 4.4 moves it on. The signature header proves the sender knows the secret, not that the payload is well-formed, so 4.4 must still validate the fields it reads.
