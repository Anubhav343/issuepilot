# AWS runbook: live deployment on EC2

This is the one-time procedure for putting IssuePilot on an EC2 instance. The application, the scripts and the policies are in the repository; the AWS resources are created by hand in the console. Re-check the Free plan's current rules and the instance types it allows on AWS's own pages on the day, because they change.

Placeholders used below: `<region>`, `<bucket-name>`, `<account-id>`, `<public-ip>`, `<key-file>`.

## 1. Account and cost safety

1. Open the account on the Free plan, not the Paid plan. Turn on multi-factor authentication for the root user and do not use it for daily work.
2. Do not enable AWS Organizations or IAM Identity Center; either converts the account to a paid plan.
3. Create a budget alert with a small threshold.

## 2. Resources

1. **S3 bucket** `<bucket-name>` in `<region>`, with Block all public access on.
2. **Instance role.** Create an IAM role for EC2 with the trust policy in `deploy/aws/ec2-trust-policy.json`, and attach an inline policy from `deploy/aws/instance-role-policy.json` after replacing `<bucket-name>`, `<region>` and `<account-id>`. The policy allows reading and writing objects in one bucket, listing that bucket, and reading parameters under `/issuepilot/prod/`. It does not allow deleting objects or reading any other parameter.
3. **SSM parameters**, type SecureString, under `/issuepilot/prod/`:
   - `POSTGRES_PASSWORD`: a new value made of letters and digits, for example `openssl rand -hex 24`.
   - `GITHUB_WEBHOOK_SECRET`: the same value the GitHub App already uses, so the App's setting does not change.
   - `GITHUB_APP_CLIENT_ID`: the App's client id.
   - `GITHUB_APP_PRIVATE_KEY`: the full contents of the App's `.pem` file.
4. **Security group** with exactly these inbound rules: SSH (22) from your current public IP as `/32`, and TCP 8000 from each range printed by `python scripts/github_hook_cidrs.py` (7 at the time of writing). GitHub changes these ranges occasionally, so run the script again if deliveries stop arriving. Your home IP can change; if SSH stops working, update the rule.
5. **Key pair.** Create one for SSH and keep the private key outside the repository.
6. **Instance.** Ubuntu Server 24.04 LTS, x86_64 (the images are built for amd64), the largest instance type the Free plan allows, since the stack needs about 690 MiB before the operating system and database growth (see decision 0014). Choose at least 20 GiB of disk if the plan allows it, attach the instance role, and require IMDSv2. Note the cost rules for the public IPv4 address; stopping and starting the instance changes it, which changes the webhook URL.

## 3. Prepare the server

From your computer, in the repository folder:

```
ssh -i <key-file> ubuntu@<public-ip> "sudo bash -s" < scripts/setup.sh
ssh -i <key-file> ubuntu@<public-ip> exit      # log in again so the docker group applies
scp -i <key-file> -r deploy scripts ubuntu@<public-ip>:/opt/issuepilot/
```

On the server:

```
cd /opt/issuepilot
aws sts get-caller-identity                      # the Arn should name the instance role
AWS_REGION=<region> bash scripts/load_secrets.sh
free -m                                          # swap should show 2 GiB
```

## 4. Deploy and check

1. On your computer, get the full SHA of a commit on `main` that CI has published (`git rev-parse origin/main`).
2. `ssh -i <key-file> ubuntu@<public-ip> "bash /opt/issuepilot/scripts/deploy.sh sha-<full SHA>"`. The script runs the smoke test on the server; port 8000 is closed to your own address, so test from the server, not your laptop.
3. Measure memory and swap with the stack idle: `docker stats --no-stream` and `free -m`. Record the numbers and the instance type in decision 0018.

## 5. Register the repository

The bot ignores repositories that are not in its database, and a new server has an empty database. Take the values from your development database:

```
docker compose exec postgres psql -U issuepilot -d issuepilot -c "select github_id, full_name, installation_id, mode, label_threshold from repos where full_name like '%sandbox'"
```

Then on the server, first in dry-run mode:

```
bash /opt/issuepilot/scripts/register_repo.sh <owner>/issuepilot-sandbox <github_id> <installation_id> dry_run 0.8
```

## 6. Connect GitHub

1. Stop the development stack and the smee forwarder on your computer so one issue is not handled twice.
2. In the GitHub App settings, set the webhook URL to `http://<public-ip>:8000/webhooks/github`. The webhook secret stays as it is. The URL is plain HTTP; see decision 0017.
3. Open a test issue on the sandbox repository. In the App's Advanced tab, the delivery should show a 2xx response. On the server, `docker compose -f /opt/issuepilot/deploy/compose.prod.yaml logs worker` should show the issue handled, and `bot_actions` should hold a dry-run row.
4. Only when that works, switch to live mode by running `register_repo.sh` again with `live`, and open one more test issue.

## 7. Backups

`BACKUP_BUCKET=<bucket-name> AWS_REGION=<region> bash scripts/backup_db.sh` dumps the database and uploads it with the instance role. List backups with `python3 scripts/s3_backup.py list postgres/`. To restore, download a dump with `s3_backup.py download` and pipe it through `gunzip -c` into `psql` on an empty database; do not restore over a database that has data.

## 8. Roll back, stop or tear down

- A bad release: `bash scripts/deploy.sh --rollback`.
- Stop the bot without touching AWS: set the repository's kill switch in the database, or change the App's webhook URL.
- Remove everything: terminate the instance, delete the bucket and the SSM parameters, then close the account when the project is finished.
