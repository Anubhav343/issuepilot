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


