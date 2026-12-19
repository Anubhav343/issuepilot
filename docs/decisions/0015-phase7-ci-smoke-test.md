# 0015 Phase 7.3: Kubernetes smoke test in CI

Result: the job passed on the 7.3 pull request, together with the other three, and `kind-smoke` is listed as a required check in the `main` ruleset.

Design: a fourth job, `kind-smoke`, runs on every pull request and every push to `main`. It builds the api and worker images, creates a kind cluster, loads the images, applies the manifests with `scripts/kind_deploy.sh`, runs `scripts/kind_smoke_test.sh` and then `scripts/check_pods.sh`. The `images` job now needs `kind-smoke` as well as `tests` and `model-gate`, so no image is published from a commit whose manifests do not start.

1. **Same scripts as the laptop.** CI sets `ENV_FILE` to a throwaway settings file and an RSA key made with `openssl genrsa`, and calls the same `kind_deploy.sh` and `create_secrets.sh` a developer runs. A manifest or script that works only on the laptop therefore fails here. The values are placeholders that exist only for the run; nothing real is available to the job.

2. **No third-party action for kind.** The job uses the `kind` and `kubectl` binaries that the GitHub-hosted Ubuntu runner provides, and prints their versions first. This is an assumption about the runner image that the first run confirms; if the tools were missing the step would fail at `kind version`.

3. **Images are built, not pulled.** `docker/build-push-action` builds with `load: true` and the tags the manifests use (`issuepilot-api:local`, `issuepilot-worker:local`), reading the same build cache as the `images` job. `kind load docker-image` copies them into the cluster.

4. **Restarts and out-of-memory kills fail the job.** `check_pods.sh` waits 90 seconds and then fails if any container has a restart count above zero or a last termination reason of `OOMKilled`. The wait exists because the worker's startup probe passes before its models have loaded (see 0013), so a late kill would otherwise slip past a green rollout. This is also the first run of the resource limits set in 0014.

5. **Evidence on failure.** A final step, which runs only when an earlier step failed, prints pod descriptions, events and the last 100 log lines of every container.

Limits:
- The job proves that the manifests apply, the migration completes, the api answers, and nothing restarts in the first 90 seconds. It does not process an event, test a rollout or measure load.
- The ruleset on `main` lists required checks by name. `kind-smoke` becomes required only when it is added in the repository settings, which cannot be done from the repository; it can be added after the job has run once, because GitHub offers only check names it has seen.
