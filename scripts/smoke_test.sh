#!/usr/bin/env bash
# Checks a running receiver: liveness, readiness, and that an unsigned webhook is rejected.
# Usage: bash scripts/smoke_test.sh [base_url]   (default http://127.0.0.1:8000)
set -euo pipefail

BASE_URL=${1:-http://127.0.0.1:8000}
ATTEMPTS=${ATTEMPTS:-30}

status_of() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$@" || true
}

expect() {
  local label=$1 want=$2
  shift 2
  local got=""
  for _ in $(seq "$ATTEMPTS"); do
    got=$(status_of "$@")
    [ "$got" = "$want" ] && { echo "ok   $label ($got)"; return 0; }
    sleep 2
  done
  echo "FAIL $label: wanted $want, got ${got:-no answer}" >&2
  return 1
}

expect "GET /healthz" 200 "$BASE_URL/healthz"
expect "GET /readyz" 200 "$BASE_URL/readyz"
expect "POST /webhooks/github without a signature" 401 -X POST -d '{}' "$BASE_URL/webhooks/github"
echo "Smoke test passed"
