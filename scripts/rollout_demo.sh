#!/usr/bin/env bash
# Shows a rolling update, a release that never becomes ready, and a rollback, on the api Deployment.
# A client pod inside the cluster calls /readyz about five times a second the whole time, so real requests are counted.
# Fails if the broken release takes ready pods away or if the rollback leaves the override in place.
set -euo pipefail
cd "$(dirname "$0")/.."

export MSYS_NO_PATHCONV=1  # stops Git Bash on Windows rewriting /tmp inside kubectl arguments

NS=issuepilot
CLIENT=rollout-client

say() { printf '\n== %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

on_exit() {
  local status=$?
  kubectl delete pod "$CLIENT" -n "$NS" --ignore-not-found --wait=false >/dev/null 2>&1 || true
  if [ "$status" -ne 0 ]; then
    echo "If the api is stuck on the broken release, run: kubectl rollout undo deployment/api -n $NS" >&2
  fi
}
trap on_exit EXIT

kubectl config current-context | grep -q '^kind-' || fail "the current kubectl context is not a kind cluster"
kubectl rollout status deployment/api -n "$NS" --timeout=60s

read -r -d '' CLIENT_CODE <<'PY' || true
import os, time, urllib.request
total = failed = 0
while True:
    try:
        with urllib.request.urlopen("http://api:8000/readyz", timeout=2) as response:
            good = response.status == 200
    except Exception:
        good = False
    total += 1
    if not good:
        failed += 1
        print(f"{time.strftime('%H:%M:%S')} request {total} failed", flush=True)
    with open("/tmp/counts.tmp", "w") as handle:
        handle.write(f"{total} {failed}\n")
    os.replace("/tmp/counts.tmp", "/tmp/counts")  # replaced in one step, so a reader never sees a half-written file
    time.sleep(0.2)
PY

counts() {
  local total failed
  read -r total failed < <(kubectl exec -n "$NS" "$CLIENT" -- cat /tmp/counts)
  echo "Client so far: $total requests, $failed failed"
}

say "Starting the client"
kubectl delete pod "$CLIENT" -n "$NS" --ignore-not-found >/dev/null
kubectl run "$CLIENT" -n "$NS" --restart=Never --image=issuepilot-api:local --image-pull-policy=Never \
  --command -- python -u -c "$CLIENT_CODE"
kubectl wait --for=condition=Ready "pod/$CLIENT" -n "$NS" --timeout=60s
sleep 5
kubectl get pods -n "$NS" -l app.kubernetes.io/name=api
counts

say "1. Rolling update (rollout restart)"
kubectl rollout restart deployment/api -n "$NS"
kubectl annotate deployment/api -n "$NS" kubernetes.io/change-cause="rolling restart" --overwrite
kubectl rollout status deployment/api -n "$NS" --timeout=180s
counts

say "2. Broken release: the api gets a wrong database password"
kubectl set env deployment/api -n "$NS" \
  DATABASE_URL="postgresql+psycopg://issuepilot:wrong-password@postgres:5432/issuepilot"
kubectl annotate deployment/api -n "$NS" kubernetes.io/change-cause="broken: wrong database password" --overwrite
if kubectl rollout status deployment/api -n "$NS" --timeout=60s; then
  fail "the broken release finished rolling out; readiness did not stop it"
fi
echo "The rollout did not finish within 60s, as expected."
kubectl get pods -n "$NS" -l app.kubernetes.io/name=api
kubectl get events -n "$NS" --field-selector reason=Unhealthy | tail -n 3
ready=$(kubectl get deployment api -n "$NS" -o jsonpath='{.status.readyReplicas}')
[ "${ready:-0}" -ge 2 ] || fail "only ${ready:-0} api pods are ready; the old pods should still be serving"
echo "Ready api pods during the broken rollout: $ready"
counts

say "3. Rollback (rollout undo)"
kubectl rollout undo deployment/api -n "$NS"
kubectl rollout status deployment/api -n "$NS" --timeout=180s
override=$(kubectl get deployment api -n "$NS" -o jsonpath='{.spec.template.spec.containers[0].env}')
[ -z "$override" ] || fail "the DATABASE_URL override is still in the Deployment"
kubectl get pods -n "$NS" -l app.kubernetes.io/name=api
kubectl rollout history deployment/api -n "$NS"

say "Summary"
counts
echo "Failed requests are reported, not asserted: a pod can drop a connection as it stops."
bash scripts/kind_smoke_test.sh
