# 0018 Phase 7.6: AWS deployment

Design: the application is deployed to one EC2 instance with the production Compose file from 0017. The instance reads its secrets from SSM Parameter Store through an instance role, and writes database backups to one S3 bucket. The procedure is `docs/aws-runbook.md`. Nothing in this record has run on AWS yet; results are added after the first deployment.

1. **No access keys anywhere.** The instance role carries the permissions (`deploy/aws/instance-role-policy.json`): read and write objects in one bucket, list that bucket, and read parameters under `/issuepilot/prod/`. It cannot delete objects, read other parameters or touch other services. The AWS CLI and boto3 pick up temporary credentials from the instance. The trust policy is `deploy/aws/ec2-trust-policy.json`.

2. **Secrets in Parameter Store.** The database password, webhook secret, App client id and App private key are SecureString parameters. `scripts/load_secrets.sh` writes `deploy/.env` and the key file with owner-only permissions, writing each to a temporary name and moving it into place. The password must be URL-safe because it is placed in `DATABASE_URL`. Standard-tier parameters are limited to 4 KB, which a 2048-bit PEM key fits.

3. **S3 holds backups, not models.** The plan names S3 for model artifacts and dataset snapshots. The champion model is already baked into the worker image and committed to the repository, so the bucket is used for compressed `pg_dump` backups instead. `scripts/s3_backup.py` uploads, lists and downloads with boto3, and `scripts/backup_db.sh` produces the dump. The script's key naming and commands are covered by `tests/test_s3_backup.py` with a fake client; nothing in the tests reaches AWS. This changes the plan's wording and is recorded here for that reason.

4. **The firewall.** Inbound is SSH from the developer's address and TCP 8000 from GitHub's published webhook ranges (`scripts/github_hook_cidrs.py` printed 7 IPv4 ranges on 2026-12-20). Nothing else is open. The ranges can change, so the script is rerun when deliveries stop.

5. **A new server has an empty database, and the bot ignores unregistered repositories.** An event for a repository that is not in `repos` becomes a permanent failure. The plan did not cover registering the sandbox repository on a new database, so `scripts/register_repo.sh` does it: it validates its inputs, passes them to `psql` as variables and defaults to dry-run mode with label threshold 0.8. Live mode is switched on separately, after a dry-run event has been seen to arrive.

6. **The instance's memory is the main risk.** The four containers measured about 690 MiB at idle under Compose (0014). `setup.sh` adds 2 GiB of swap with low swappiness. The instance type is chosen on the day from what the Free plan allows.

Limits:
- Instance size, measured memory with swap, and the first end-to-end delivery are not yet known; `[X]` marks them until they are measured.
- The webhook is plain HTTP (0017). The firewall limits who can reach port 8000, but the payload is readable in transit.
- `scripts/setup.sh`, `load_secrets.sh`, `s3_backup.py` and `backup_db.sh` have been run only against fakes or in dry-run mode.
- A rollback does not undo a database migration.
