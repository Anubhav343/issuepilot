#!/usr/bin/env bash
# Opens a port-forward to the api Service, runs the smoke test through it, then closes the tunnel.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT=${PORT:-18000}
kubectl port-forward service/api "$PORT:8000" -n issuepilot >/dev/null &
forward_pid=$!
trap 'kill "$forward_pid" 2>/dev/null || true' EXIT
sleep 3
bash scripts/smoke_test.sh "http://127.0.0.1:$PORT"
