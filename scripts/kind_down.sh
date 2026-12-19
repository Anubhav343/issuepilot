#!/usr/bin/env bash
# Deletes the kind cluster, including the Postgres volume inside it.
set -euo pipefail
kind delete cluster --name "${CLUSTER:-issuepilot}"
