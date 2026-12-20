#!/usr/bin/env bash
# Prepares a fresh Ubuntu 24.04 server: Docker with the Compose plugin, the AWS CLI and boto3, a swap file, and the application folders.
# Usage: sudo bash scripts/setup.sh        Preview without changing anything: DRY_RUN=1 bash scripts/setup.sh
# Safe to run again: each step is skipped when it is already done.
set -euo pipefail

DRY_RUN=${DRY_RUN:-0}
SWAP_GB=${SWAP_GB:-2}
APP_DIR=${APP_DIR:-/opt/issuepilot}
APP_USER=${SUDO_USER:-${USER:-root}}

say() { printf '\n== %s\n' "$*"; }
run() {
  if [ "$DRY_RUN" = 1 ]; then echo "+ $*"; else "$@"; fi
}

if [ "$DRY_RUN" != 1 ]; then
  [ "$(id -u)" -eq 0 ] || { echo "error: run with sudo: sudo bash scripts/setup.sh" >&2; exit 1; }
  # shellcheck disable=SC1091
  . /etc/os-release
  [ "${ID:-}" = ubuntu ] && [ "${VERSION_ID:-}" = "24.04" ] || { echo "error: written for Ubuntu 24.04, found ${PRETTY_NAME:-unknown}" >&2; exit 1; }
fi

say "Docker"
if command -v docker >/dev/null 2>&1; then
  echo "Docker is already installed"
else
  run apt-get update
  run apt-get install -y ca-certificates curl
  run install -m 0755 -d /etc/apt/keyrings
  run curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  run chmod a+r /etc/apt/keyrings/docker.asc
  run sh -c 'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" > /etc/apt/sources.list.d/docker.list'
  run apt-get update
  run apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
# Starts Docker now and at every boot, which is what lets restart policies bring the stack back after a reboot.
run systemctl enable --now docker
run usermod -aG docker "$APP_USER"

say "AWS CLI and boto3"
if command -v aws >/dev/null 2>&1; then
  echo "The AWS CLI is already installed"
else
  run snap install aws-cli --classic
fi
run apt-get install -y python3-boto3

say "Swap (${SWAP_GB} GiB)"
if [ "$DRY_RUN" != 1 ] && [ -n "$(swapon --show --noheadings)" ]; then
  echo "Swap is already active"
else
  run fallocate -l "${SWAP_GB}G" /swapfile
  run chmod 600 /swapfile
  run mkswap /swapfile
  run swapon /swapfile
  if [ "$DRY_RUN" = 1 ] || ! grep -q '^/swapfile ' /etc/fstab; then
    run sh -c "echo '/swapfile none swap sw 0 0' >> /etc/fstab"
  fi
  # A low value makes the kernel use swap only under real memory pressure.
  run sh -c "echo 'vm.swappiness=10' > /etc/sysctl.d/99-issuepilot.conf"
  run sysctl -p /etc/sysctl.d/99-issuepilot.conf
fi

say "Application folders in $APP_DIR"
run install -d -o "$APP_USER" -g "$APP_USER" "$APP_DIR" "$APP_DIR/deploy" "$APP_DIR/scripts"
run install -d -m 700 -o "$APP_USER" -g "$APP_USER" "$APP_DIR/deploy/secrets"

cat <<EOT

Done. Next steps, as $APP_USER:
  1. Log out and back in so the docker group applies.
  2. Copy deploy/ and scripts/ into $APP_DIR (see deploy/README.md).
  3. Create $APP_DIR/deploy/.env from deploy/.env.example and put the GitHub App key in $APP_DIR/deploy/secrets/github_app_key.pem (mode 600).
  4. Run: bash $APP_DIR/scripts/deploy.sh sha-<commit>
EOT
