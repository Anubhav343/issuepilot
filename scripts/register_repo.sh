#!/usr/bin/env bash
# Registers (or updates) a repository in the production database. The bot ignores repositories that are not registered.
# Usage: bash scripts/register_repo.sh <owner/name> <github_repo_id> <installation_id> [dry_run|live] [label_threshold]
# Defaults: dry_run mode and label threshold 0.8. Live mode makes the bot post to GitHub, so switch it on deliberately.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY_DIR="${DEPLOY_DIR:-$ROOT/deploy}"

die() { echo "error: $*" >&2; exit 1; }

[ $# -ge 3 ] || die "usage: bash scripts/register_repo.sh <owner/name> <github_repo_id> <installation_id> [dry_run|live] [label_threshold]"
full_name=$1
github_id=$2
installation_id=$3
mode=${4:-dry_run}
label_threshold=${5:-0.8}

[[ "$full_name" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || die "the repository must look like owner/name"
[[ "$github_id" =~ ^[0-9]+$ ]] || die "the GitHub repository id must be a number"
[[ "$installation_id" =~ ^[0-9]+$ ]] || die "the installation id must be a number"
[ "$mode" = dry_run ] || [ "$mode" = live ] || die "the mode must be dry_run or live"
[[ "$label_threshold" =~ ^(0?\.[0-9]+|1(\.0+)?)$ ]] || die "the label threshold must be a number between 0 and 1"
[ -f "$DEPLOY_DIR/state/current_tag" ] || die "nothing deployed yet (no deploy/state/current_tag)"

# The Compose file needs IMAGE_TAG to be set even for commands that start nothing.
IMAGE_TAG=$(cat "$DEPLOY_DIR/state/current_tag")
export IMAGE_TAG

# Values reach psql as variables, never pasted into the SQL text. The inner sh -c gives psql the container's own user and database.
docker compose -f "$DEPLOY_DIR/compose.prod.yaml" exec -T postgres \
  sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 "$@"' sh \
  -v full_name="$full_name" -v github_id="$github_id" -v installation_id="$installation_id" \
  -v mode="$mode" -v label_threshold="$label_threshold" <<'SQL'
INSERT INTO repos (github_id, full_name, installation_id, mode, label_threshold)
VALUES (:github_id, :'full_name', :installation_id, :'mode', :label_threshold)
ON CONFLICT (github_id) DO UPDATE
SET full_name = EXCLUDED.full_name,
    installation_id = EXCLUDED.installation_id,
    mode = EXCLUDED.mode,
    label_threshold = EXCLUDED.label_threshold
RETURNING id, github_id, full_name, installation_id, mode, label_threshold, duplicate_threshold, kill_switch, max_comments_per_hour;
SQL
