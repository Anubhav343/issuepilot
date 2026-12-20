#!/usr/bin/env bash
# Writes deploy/.env and the GitHub App key from SSM Parameter Store, using the instance role (no access keys).
# Usage: AWS_REGION=<region> bash scripts/load_secrets.sh
# Parameters read, all under /issuepilot/prod/: POSTGRES_PASSWORD, GITHUB_WEBHOOK_SECRET, GITHUB_APP_CLIENT_ID, GITHUB_APP_PRIVATE_KEY.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY_DIR="${DEPLOY_DIR:-$ROOT/deploy}"
PREFIX=${SSM_PREFIX:-/issuepilot/prod}

die() { echo "error: $*" >&2; exit 1; }

[ -n "${AWS_REGION:-}" ] || die "set AWS_REGION, for example AWS_REGION=eu-west-1"
command -v aws >/dev/null || die "the AWS CLI is not installed; run scripts/setup.sh"

get() {
  aws ssm get-parameter --region "$AWS_REGION" --name "$PREFIX/$1" --with-decryption \
    --query Parameter.Value --output text
}

password=$(get POSTGRES_PASSWORD)
# The password goes into a URL unencoded, so only URL-safe characters are accepted.
case "$password" in
  ""|*[!A-Za-z0-9._~-]*) die "POSTGRES_PASSWORD must be non-empty and use only letters, digits and . _ ~ -" ;;
esac
webhook_secret=$(get GITHUB_WEBHOOK_SECRET)
client_id=$(get GITHUB_APP_CLIENT_ID)

# Files are created readable by the owner only, and moved into place once complete.
umask 077
mkdir -p "$DEPLOY_DIR/secrets"
get GITHUB_APP_PRIVATE_KEY > "$DEPLOY_DIR/secrets/github_app_key.pem.tmp"
mv "$DEPLOY_DIR/secrets/github_app_key.pem.tmp" "$DEPLOY_DIR/secrets/github_app_key.pem"

cat > "$DEPLOY_DIR/.env.tmp" <<EOT
POSTGRES_USER=issuepilot
POSTGRES_PASSWORD=$password
POSTGRES_DB=issuepilot
GITHUB_WEBHOOK_SECRET=$webhook_secret
GITHUB_APP_CLIENT_ID=$client_id
MLFLOW_TRACKING_URI=sqlite:///mlflow.db
EOT
mv "$DEPLOY_DIR/.env.tmp" "$DEPLOY_DIR/.env"
echo "Wrote $DEPLOY_DIR/.env and $DEPLOY_DIR/secrets/github_app_key.pem"
