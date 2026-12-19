#!/usr/bin/env bash
# Fails if any container in the issuepilot namespace has restarted or was killed for running out of memory.
# It waits first, because the worker's startup probe passes before its models have finished loading.
set -euo pipefail

NS=issuepilot
WAIT_SECONDS=${WAIT_SECONDS:-90}

echo "Waiting ${WAIT_SECONDS}s so a late failure has time to show"
sleep "$WAIT_SECONDS"

report=$(kubectl get pods -n "$NS" -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.restartCount}{" "}{.lastState.terminated.reason}{end}{"\n"}{end}')
echo "$report"

if echo "$report" | awk '$2 > 0 || $3 == "OOMKilled" { bad = 1 } END { exit !bad }'; then
  echo "error: a container restarted or ran out of memory" >&2
  exit 1
fi
echo "No restarts"
