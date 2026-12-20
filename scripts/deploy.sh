#!/usr/bin/env bash
# Deploys one published image tag with Docker Compose, checks the receiver, and remembers the previous tag.
# Usage: bash scripts/deploy.sh sha-<40 hex characters>
#        bash scripts/deploy.sh --rollback      (redeploys the previous tag)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY_DIR="${DEPLOY_DIR:-$ROOT/deploy}"
STATE_DIR="$DEPLOY_DIR/state"
API_PORT="${API_PORT:-8000}"

die() { echo "error: $*" >&2; exit 1; }

usage() { die "usage: bash scripts/deploy.sh sha-<40 hex characters> | --rollback"; }

compose() { docker compose -f "$DEPLOY_DIR/compose.prod.yaml" "$@"; }

read_state() { [ -f "$STATE_DIR/$1" ] && cat "$STATE_DIR/$1" || true; }

deploy_tag() {
  local tag=$1 current
  [[ "$tag" =~ ^sha-[0-9a-f]{40}$ ]] || die "the tag must look like sha- followed by 40 hex characters, got: $tag"

  command -v docker >/dev/null || die "docker is not installed"
  docker compose version >/dev/null 2>&1 || die "the docker compose plugin is not installed"
  [ -f "$DEPLOY_DIR/.env" ] || die "$DEPLOY_DIR/.env not found; copy deploy/.env.example and fill it in"

  mkdir -p "$STATE_DIR"
  current=$(read_state current_tag)

  export IMAGE_TAG="$tag"
  echo "Deploying $tag"
  compose pull
  compose up -d --remove-orphans

  if [ -n "$current" ] && [ "$current" != "$tag" ]; then
    echo "$current" > "$STATE_DIR/previous_tag"
  fi
  echo "$tag" > "$STATE_DIR/current_tag"

  if ! bash "$ROOT/scripts/smoke_test.sh" "http://127.0.0.1:$API_PORT"; then
    compose ps || true
    compose logs --tail=50 api worker || true
    die "the smoke test failed for $tag; run: bash scripts/deploy.sh --rollback"
  fi
  echo "Deployed $tag (previous: $(read_state previous_tag || true))"
}

case "${1:-}" in
  "") usage ;;
  --rollback)
    previous=$(read_state previous_tag)
    [ -n "$previous" ] || die "there is no previous tag recorded"
    deploy_tag "$previous"
    ;;
  *) deploy_tag "$1" ;;
esac
