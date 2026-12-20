# 0017 Phase 7.5: production Compose, server setup and scripted deploy

Result: the production Compose file and `scripts/deploy.sh` worked on the developer's computer against the published images. `setup.sh` has not run on a server.

Design: `deploy/compose.prod.yaml` runs the stack from published images; `scripts/setup.sh` prepares an Ubuntu 24.04 server; `scripts/deploy.sh` deploys one tag, checks it and records it. `setup.sh` was checked with its dry-run mode and `deploy.sh` against a fake `docker`, and then both were tried locally as described in `deploy/README.md`; the first run on a server is the EC2 instance in 7.6.

1. **Deploys are scripted and manual.** The plan asks for SSH from your own IP only and also for CI to deploy over SSH. GitHub's runners have changing addresses, so both cannot hold. The choice made on 2026-12-20 keeps SSH restricted: CI publishes images tagged `sha-<commit>` and a person runs `deploy.sh` over SSH. This is scripted deployment, not continuous deployment, and the resume should say so. CI deployment through AWS Systems Manager with an OIDC role is the way to add it later without opening SSH.

2. **The webhook uses plain HTTP.** Decided on 2026-12-20. An HTTPS endpoint on a bare EC2 address needs a reverse proxy and a domain, which are outside the tech stack. GitHub signs each payload and the receiver rejects a bad signature, so tampering is detected; the payload itself is readable in transit. That is acceptable for issue text on a public sandbox repository and would not be for private repositories.

3. **One published port.** Only the api port is published. Postgres and Redis stay inside the Compose network, and the production project has its own name so its volume never mixes with the development stack's.

4. **Tags are validated before use.** `deploy.sh` accepts only `sha-` followed by 40 hex characters, because the tag may come from CI or a person. One tag is one commit, so rollback means redeploying the previous tag; the script records the current and previous tags in `deploy/state/`, which is gitignored.

5. **Setup is idempotent and previewable.** `setup.sh` skips Docker and swap when they exist and has a `DRY_RUN=1` mode. It adds 2 GiB of swap with low swappiness because memory is the main risk on a small instance (see 0014). Container logs are capped at three 10 MB files each so they cannot fill the disk.

6. **Images are public**, so the server pulls without logging in. Ubuntu 24.04 was chosen for the instance.

Limits:
- Rollback does not undo a database migration, because the api migrates on start (0011); migrations must stay compatible with the previous release.
- The database on a new server starts empty. Duplicate search is scoped to one repository, so the sandbox repository's own issues are all it needs.
- Secrets are files on the server in this step. Moving them to SSM Parameter Store is 7.6.
