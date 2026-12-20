# 0016 Phase 7.4: rolling update and rollback

Result: `scripts/rollout_demo.sh` ran on a local kind cluster and its checks passed: during the broken release the api kept its two ready pods, and after `kubectl rollout undo` the database override was gone and the smoke test passed. The client inside the cluster reported 1 failed request; the total number of requests and the step where it failed were not recorded. The pull request that added the demo passed all required checks, including `kind-smoke`, which runs it on a fresh cluster.

1. **The api Deployment allows one extra pod and no missing pod** (`maxSurge: 1`, `maxUnavailable: 0`), so a new pod must be ready before an old one stops. A release whose pods never become ready therefore stalls with the old pods still serving.

2. **The broken release is a wrong database password**, set with `kubectl set env`. The new pod starts and passes the liveness check, so it is not restarted, but `/readyz` returns 503 because the database check fails. This shows readiness gating a rollout without building a second image.

3. **Rollback is `kubectl rollout undo`**, which scales the previous ReplicaSet back up. The script asserts that the override is gone from the Deployment afterwards. A rollback reverts the Deployment only; it does not undo a database migration, so migrations must stay compatible with the previous release.

4. **What is asserted and what is only reported.** The script fails if fewer than two api pods are ready during the broken rollout or if the override survives the rollback. The client's failed-request count is printed and not asserted, because a stopping pod can drop a connection and a flaky required check would be worse than an honest number.

5. **CI runs the demonstration** as the last step of `kind-smoke`, so the rollback claim is tested on every pull request.

Limits:
- The demonstration used a single node and port-forward for the final smoke test; it does not measure behaviour under load.
