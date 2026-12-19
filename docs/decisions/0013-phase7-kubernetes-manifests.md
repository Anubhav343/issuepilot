# 0013 Phase 7.1: Kubernetes manifests and the readiness route

Result: `k8s/base/` holds manifests for the namespace, a ConfigMap, Redis, Postgres, a migration Job, the api and the worker. They have not yet been applied to a cluster (that is 7.2), so no behaviour is claimed beyond the YAML parsing and the new tests passing: the suite reports 394 passed and 0 skipped.

1. **Readiness is separate from liveness.** `GET /readyz` runs `SELECT 1` and a Redis `PING` and returns 503 with the names of what failed, never the error text. `GET /healthz` is unchanged and makes no external call. The api's liveness probe uses `/healthz` and its readiness probe uses `/readyz`, so a Redis outage removes api pods from the Service without restarting them.

2. **Migrations run as a Job.** The api image still migrates on start (decision 0011), which Compose relies on. In Kubernetes the api Deployment overrides the container command to run only `uvicorn`, and the `migrate` Job overrides it to run only `alembic upgrade head`. No image change was needed. Options not taken: a `RUN_MIGRATIONS` switch inside the image, and a separate `migrate` image target. A Job's pod template cannot be edited, so the scripts in 7.5 delete the old Job before applying. A rollback of the api does not undo a migration, so migrations must stay compatible with the previous release.

3. **Postgres is a StatefulSet.** One replica, a 2 Gi volume claim, `PGDATA` set to a subfolder of the mount, and a headless Service named `postgres` so `DATABASE_URL` is unchanged. The image is the same pgvector tag as Compose and CI. The cluster database starts empty; the development data is not copied in.

4. **Redis is a Deployment without persistence.** The queue can be rebuilt because events stay `received` in Postgres and the worker sweeps them.

5. **Secrets are not in git.** `k8s/secret.example.yaml` holds placeholders and sits outside `k8s/base/`, so `kubectl apply -f k8s/base` cannot overwrite real values. The GitHub App key is its own Secret, mounted as a file and made readable to uid 10001 through `fsGroup`. The GitHub App client id lives in the Secret too, so no placeholder in a committed file is ever applied. `scripts/create_secrets.sh` builds `DATABASE_URL` for the in-cluster host from the ConfigMap's user and database names and the password in `.env`.

6. **The worker uses the Recreate strategy.** One worker runs at a time, so two never claim from the queue during an update.

7. **Images.** The manifests reference `issuepilot-api:local` and `issuepilot-worker:local` with `imagePullPolicy: IfNotPresent`, to be loaded into kind with `kind load docker-image` in 7.2. Pulling from GHCR is a later choice.

Limits:
- The worker's probes run a new Python process that pings Redis, as the Dockerfile healthcheck does. They prove Redis is reachable, not that the worker loop is alive or that the models finished loading, so the startup probe only gives time and does not detect a hung worker.
- All CPU and memory values are starting guesses. Measured values replace them in 7.2: worker [X] MiB, api [X] MiB, Postgres [X] MiB.
- Containers do not yet set `runAsNonRoot` or drop capabilities; the application images already run as uid 10001.
