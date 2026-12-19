#!/usr/bin/env bash
# Creates the two Secrets in the cluster from the local .env and the GitHub App key file.
# Nothing is written to disk, and re-running it updates the Secrets in place.
set -euo pipefail
cd "$(dirname "$0")/.."

NAMESPACE=issuepilot
ENV_FILE=${ENV_FILE:-.env}
CONFIGMAP=k8s/base/10-configmap.yaml

[ -f "$ENV_FILE" ] || { echo "error: $ENV_FILE not found" >&2; exit 1; }

# Reads KEY=value from .env, dropping a Windows carriage return and surrounding quotes.
env_value() {
  { grep -E "^$1=" "$ENV_FILE" || true; } | head -n1 | cut -d= -f2- | tr -d '\r' | sed -e 's/^"//' -e 's/"$//'
}

required() {
  local value
  value=$(env_value "$1")
  [ -n "$value" ] || { echo "error: $1 is missing or empty in $ENV_FILE" >&2; exit 1; }
  printf '%s' "$value"
}

# The ConfigMap is the single source for the database user and name.
config_value() {
  grep -E "^  $1:" "$CONFIGMAP" | head -n1 | sed 's/^[^:]*: *//' | tr -d '\r'
}

db_user=$(config_value POSTGRES_USER)
db_name=$(config_value POSTGRES_DB)
db_password=$(required POSTGRES_PASSWORD)
webhook_secret=$(required GITHUB_WEBHOOK_SECRET)
client_id=$(required GITHUB_APP_CLIENT_ID)
key_path=$(required GITHUB_APP_PRIVATE_KEY_PATH)

# The password goes into a URL unencoded, so only URL-safe characters are accepted.
case "$db_password" in
  *[!A-Za-z0-9._~-]*) echo "error: POSTGRES_PASSWORD must use only letters, digits and . _ ~ -" >&2; exit 1 ;;
esac
[ -f "$key_path" ] || { echo "error: GitHub App key not found at $key_path" >&2; exit 1; }

echo "Creating Secret issuepilot-secrets"
kubectl create secret generic issuepilot-secrets --namespace "$NAMESPACE" \
  --from-literal=POSTGRES_PASSWORD="$db_password" \
  --from-literal=DATABASE_URL="postgresql+psycopg://${db_user}:${db_password}@postgres:5432/${db_name}" \
  --from-literal=GITHUB_WEBHOOK_SECRET="$webhook_secret" \
  --from-literal=GITHUB_APP_CLIENT_ID="$client_id" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "Creating Secret github-app-key"
kubectl create secret generic github-app-key --namespace "$NAMESPACE" \
  --from-file=key.pem="$key_path" \
  --dry-run=client -o yaml | kubectl apply -f -
