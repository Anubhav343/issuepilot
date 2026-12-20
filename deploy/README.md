# Deploying to a single server

`deploy/compose.prod.yaml` runs Postgres, Redis, the api and the worker from images published to GHCR by CI. Only the api port is published; Postgres and Redis are reachable inside the Compose network only. The server is expected to run Ubuntu 24.04.

## One-time server setup

1. Run `sudo bash scripts/setup.sh` on the server. It installs Docker with the Compose plugin, enables Docker at boot, adds a 2 GiB swap file and creates `/opt/issuepilot`. `DRY_RUN=1 bash scripts/setup.sh` prints the steps without running them.
2. From your computer, copy the deployment files: `scp -r deploy scripts <user>@<host>:/opt/issuepilot/`.
3. On the server, create `/opt/issuepilot/deploy/.env` from `deploy/.env.example`, and place the GitHub App key at `/opt/issuepilot/deploy/secrets/github_app_key.pem` with mode 600.

## Deploying a commit

CI publishes `ghcr.io/anubhav343/issuepilot-api` and `issuepilot-worker` with the tag `sha-<full commit SHA>` on every merge to `main`. Deploy one:

```
ssh <user>@<host> "bash /opt/issuepilot/scripts/deploy.sh sha-<full commit SHA>"
```

The script pulls the images, replaces the containers, runs `scripts/smoke_test.sh` against the receiver and records the tag in `deploy/state/`. If the check fails it says so and leaves the previous tag recorded.

## Rolling back

```
ssh <user>@<host> "bash /opt/issuepilot/scripts/deploy.sh --rollback"
```

This redeploys the previous tag. It does not undo a database migration, because the api applies migrations when it starts; migrations must stay compatible with the previous release.

## Trying it on your own computer

Stop the development stack first (`docker compose down`) because both use port 8000. Copy `deploy/.env.example` to `deploy/.env`, copy your GitHub App key to `deploy/secrets/github_app_key.pem`, then run `bash scripts/deploy.sh sha-<full SHA of a commit on main>`. The production stack uses its own volume, so it starts with an empty database.

## On AWS

The full procedure for an EC2 instance is in `docs/aws-runbook.md`. On the server, `scripts/load_secrets.sh` writes `deploy/.env` and the GitHub App key from SSM Parameter Store using the instance role, so no access keys are stored. `scripts/register_repo.sh` registers a repository in the database, which a new server needs before the bot acts on it. `scripts/backup_db.sh` uploads a compressed database dump to S3.
