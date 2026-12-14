#!/usr/bin/env bash
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root: sudo bash deploy/aws/install-docker-ubuntu.sh" >&2
  exit 1
fi
if ! grep -qi 'ubuntu' /etc/os-release; then
  echo "This helper targets Ubuntu. Follow the Docker installation guide for your OS." >&2
  exit 1
fi
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 ca-certificates curl unzip
systemctl enable --now docker
install -d -o ubuntu -g ubuntu -m 0750 /opt/dinesphere
printf 'Docker and Compose are ready. Copy the project into /opt/dinesphere, configure its root .env, then run docker compose up -d --build.\n'
