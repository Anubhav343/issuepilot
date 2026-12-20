#!/usr/bin/env bash
# Dumps the production database, compresses it and uploads it to the backup bucket.
# Usage: BACKUP_BUCKET=<bucket> AWS_REGION=<region> bash scripts/backup_db.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY_DIR="${DEPLOY_DIR:-$ROOT/deploy}"

[ -n "${BACKUP_BUCKET:-}" ] || { echo "error: set BACKUP_BUCKET" >&2; exit 1; }
[ -f "$DEPLOY_DIR/state/current_tag" ] || { echo "error: nothing deployed yet (no deploy/state/current_tag)" >&2; exit 1; }


IMAGE_TAG=$(cat "$DEPLOY_DIR/state/current_tag")
export IMAGE_TAG

dump=$(mktemp)
trap 'rm -f "$dump"' EXIT

docker compose -f "$DEPLOY_DIR/compose.prod.yaml" exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$dump"
echo "Dump size: $(wc -c < "$dump") bytes"
python3 "$ROOT/scripts/s3_backup.py" upload "$dump"
