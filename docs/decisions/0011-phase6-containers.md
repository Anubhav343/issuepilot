# 0011 Phase 6.1: containers and the model folder

Result: `docker compose up --build` starts Postgres, Redis, the api and the worker. The api applies the Alembic migrations and then serves; the worker starts only after the api is healthy and loads the labeler and the embedder from folders baked into its image, with no registry and no network. Checked on the laptop: `/healthz` answered `ok`, the api process runs as user id 10001, and the worker logged `models ready: BAAI/bge-small-en-v1.5+template-stripped, issuepilot-labeler version 1` followed by `worker started`. The new tests pass and the suite reports 0 skipped.

1. **Model delivery.** Three options were considered. Mounting `mlflow.db` and `mlruns/` fails because both are gitignored and the registry records artifact locations. Fetching from a tracking server needs a hosted service and a credential that do not exist. Baking an exported folder into the image was chosen. `ml/serving/export_champion.py` copies the champion into `models/labeler/` (6.7 MB, committed) and writes `registry.json` with the model name, alias and version; it exports by version number, so a moved alias cannot change what lands in the folder, and it refuses to replace a folder it did not make. `Labeler.from_directory` reads the version from `registry.json`. Local runs still load `models:/issuepilot-labeler@champion`.

2. **Images.** One `Dockerfile` with two targets. `api` holds the receiver and Alembic and has no PyTorch. `worker` holds `ml/`, `services/`, CPU PyTorch 2.11.0 (installed first from the PyTorch CPU index, as in CI), the model folder and the embedder. Both start from `python:3.12-slim-trixie`, install into a virtual environment in a builder stage, copy only that environment into the runtime stage and run as a fixed non-root user. `.dockerignore` keeps `.env`, `secrets/`, `data/`, `artifacts/`, `mlruns/`, `mlflow.db` and `.git` out of the build context. No secret is copied into an image.

3. **Dependency lists.** `requirements-base.txt`, `requirements-api.txt` and `requirements-worker.txt` are split by what each entry point imports; `requirements-ci.txt` includes the api and worker lists plus the test tools, so each version is pinned once. `numpy` and `joblib` are pinned to the versions recorded with the registered model.

4. **Embedder weights.** The image build saves `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` to `/opt/embedder`, and the worker runs with `HF_HUB_OFFLINE=1`. `Embedder.load` accepts that folder through `EMBEDDER_MODEL_DIR`; `LABELER_MODEL_DIR` is the matching setting for the labeler. They are the only optional settings in `services/common/config.py`.

5. **Startup and health.** The api command is `alembic upgrade head` followed by `uvicorn services.webhook.app:create_app --factory`; only this container migrates, so two containers never migrate at once. Its healthcheck calls the new `GET /healthz`, which touches neither the database nor the queue, so a Redis outage does not mark a running receiver unhealthy. The worker waits for a healthy api, which means the migrations have finished, and for healthy Postgres and Redis. The worker's healthcheck pings Redis.

6. **Compose.** `env_file: .env` supplies settings at run time; `DATABASE_URL` and `REDIS_URL` are overridden to the service names `postgres` and `redis`, because `127.0.0.1` inside a container is the container itself. The GitHub App key is a mounted secret file read from `GITHUB_APP_PRIVATE_KEY_PATH` on the host and exposed at `/run/secrets/github_app_key`. The api is published on `127.0.0.1:8000`; the smee client stays on the laptop. `postgres` and `redis` are unchanged, so `docker compose up -d postgres redis` still serves local development.

7. **Postgres tag.** Compose and `ci.yml` now pin `pgvector/pgvector:0.8.7-pg17`, the version Phase 4 was built and measured on (see 0005). The floating `pg17` tag moved to pgvector 1.0.0 on 8 December 2026, so the CI run of 16 December most likely used a different version from the laptop. The `setup-python` cache key now lists all four requirements files.

8. **Bug found and fixed.** The first worker start crashed in a loop with `FileNotFoundError: No such file or directory: /opt/embedder/model.safetensors`. The weights file was saved readable by root only (mode 0600) while the worker runs as user 10001. The embedder stage now ends with `chmod -R a+rX /opt/embedder`. The restart policy `unless-stopped` turned the crash into a start-crash-start loop, which is why the worker looked "running" in between.

9. **Limitations.**
    - The image is a snapshot of the champion. Moving the alias in a laptop registry changes nothing until the folder is exported, committed and the image rebuilt.
    - The worker healthcheck shows that Redis is reachable, not that the worker loop is alive; a heartbeat would be the stronger check.
    - MLflow warns that the model was saved with CloudPickle 3.1.2 and the image runs 3.1.3; the model loads and predicts, but the version is not pinned.
    - A signed webhook was sent through the containers and handled; the delivery was checked by hand and is not automated.
    - CI built nothing in 6.1 and had not run with the new requirement lists and the pinned Postgres tag; 6.2 adds both (see 0012).
    - The stack runs only on this laptop, with the smee client forwarding events to it.
