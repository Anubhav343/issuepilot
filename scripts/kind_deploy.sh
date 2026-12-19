#!/usr/bin/env bash
# Applies the manifests in the right order and waits until each part is ready.
set -euo pipefail
cd "$(dirname "$0")/.."

NS=issuepilot
kubectl config current-context | grep -q '^kind-' || { echo "error: the current kubectl context is not a kind cluster" >&2; exit 1; }

echo "Namespace, config and Secrets"
kubectl apply -f k8s/base/00-namespace.yaml
kubectl apply -f k8s/base/10-configmap.yaml
bash scripts/create_secrets.sh

echo "Redis and Postgres"
kubectl apply -f k8s/base/20-redis.yaml -f k8s/base/30-postgres.yaml
kubectl rollout status deployment/redis -n "$NS" --timeout=120s
kubectl rollout status statefulset/postgres -n "$NS" --timeout=240s

# A Job's pod template cannot be changed, so the old one is removed first.
echo "Migration"
kubectl delete job migrate -n "$NS" --ignore-not-found
kubectl apply -f k8s/base/40-migrate-job.yaml
if ! kubectl wait --for=condition=complete job/migrate -n "$NS" --timeout=300s; then
  kubectl logs job/migrate -n "$NS" --tail=50 || true
  echo "error: the migration did not complete" >&2
  exit 1
fi

echo "Api and worker"
kubectl apply -f k8s/base/50-api.yaml -f k8s/base/60-worker.yaml
kubectl rollout status deployment/api -n "$NS" --timeout=180s
kubectl rollout status deployment/worker -n "$NS" --timeout=600s
kubectl get pods -n "$NS"
