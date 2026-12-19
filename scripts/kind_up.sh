#!/usr/bin/env bash
# Builds both images, creates the kind cluster if it does not exist, and loads the images into it.
set -euo pipefail
cd "$(dirname "$0")/.."

CLUSTER=${CLUSTER:-issuepilot}

for tool in docker kind kubectl; do
  command -v "$tool" >/dev/null || { echo "error: $tool is not installed or not on PATH" >&2; exit 1; }
done
docker info >/dev/null 2>&1 || { echo "error: Docker is not running" >&2; exit 1; }

echo "Building images"
docker build --target api -t issuepilot-api:local .
docker build --target worker -t issuepilot-worker:local .

if kind get clusters | grep -qx "$CLUSTER"; then
  echo "Cluster $CLUSTER already exists"
else
  echo "Creating cluster $CLUSTER"
  kind create cluster --name "$CLUSTER"
fi

echo "Loading images into the cluster"
kind load docker-image issuepilot-api:local issuepilot-worker:local --name "$CLUSTER"
kubectl config use-context "kind-$CLUSTER" >/dev/null
echo "Done. Next: bash scripts/kind_deploy.sh"
