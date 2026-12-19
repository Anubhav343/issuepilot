# Running IssuePilot on kind

These manifests run the same stack as `compose.yaml` on a local Kubernetes cluster (kind). They are for practice and for the CI smoke test; the live deployment is Docker Compose on EC2.

Requirements: Docker running, `kind`, `kubectl`, and a `.env` and GitHub App key as described in `.env.example`. Run the commands from the repository root with Git Bash or a Linux shell.

| Step | Command |
| --- | --- |
| Build the images, create the cluster, load the images | `bash scripts/kind_up.sh` |
| Create the Secrets, apply the manifests, wait until ready | `bash scripts/kind_deploy.sh` |
| Check the receiver through a port-forward | `bash scripts/kind_smoke_test.sh` |
| Read each pod's memory in MiB | `bash scripts/measure_memory.sh` |
| Delete the cluster and its volume | `bash scripts/kind_down.sh` |

Layout:

- `k8s/base/` holds the objects that are applied, numbered in apply order: namespace, ConfigMap, Redis, Postgres, the migration Job, the api and the worker.
- `k8s/secret.example.yaml` is a template with placeholders. It is outside `base/` so it can never be applied by accident. `scripts/create_secrets.sh` creates the real Secrets from `.env` and the key file without writing them to disk.

The migration runs as the `migrate` Job, and the api Deployment starts only `uvicorn`. After changing an image, delete the Job before applying again (`kind_deploy.sh` does this).

The api is reached with `kubectl port-forward service/api 8000:8000 -n issuepilot`; there is no Ingress.

## Rolling update and rollback

`bash scripts/rollout_demo.sh` runs the whole demonstration against the cluster from `kind_deploy.sh`. A client pod inside the cluster calls the api's `/readyz` about five times a second throughout, and the script reports how many requests failed.

1. **Rolling update.** `kubectl rollout restart deployment/api` replaces the two pods one at a time. The Deployment allows one extra pod and no missing pod (`maxSurge: 1`, `maxUnavailable: 0`), so a new pod must be ready before an old one stops.
2. **Broken release.** `kubectl set env` gives the api a wrong database password. The new pod starts and passes the liveness check, so it is not restarted, but `/readyz` returns 503 because it cannot reach the database. It never becomes ready, the rollout stalls, and the two old pods keep serving.
3. **Rollback.** `kubectl rollout undo deployment/api` scales the previous ReplicaSet back up. The script then checks that the override is gone and runs the smoke test.

The script exits non-zero if the broken release leaves fewer than two ready pods or if the rollback leaves the override in place. Failed client requests are printed but not asserted. A rollback reverts the Deployment only; it does not undo a database migration.

To follow along by hand, use `kubectl rollout status deployment/api -n issuepilot`, `kubectl get pods -n issuepilot -w` and `kubectl rollout history deployment/api -n issuepilot`.
