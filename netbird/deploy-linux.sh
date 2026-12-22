#!/usr/bin/env bash
set -euo pipefail

: "${NETBIRD_DOMAIN:?Set NETBIRD_DOMAIN to your public DNS name, e.g. netbird.example.com}"
: "${NETBIRD_LETSENCRYPT_EMAIL:?Set NETBIRD_LETSENCRYPT_EMAIL for certificate notifications}"

for cmd in curl docker jq; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "Missing prerequisite: $cmd" >&2
    exit 1
  }
done
docker compose version >/dev/null

if [[ "$EUID" -ne 0 ]]; then
  echo "Run this installer as root (for example: sudo -E ./netbird/deploy-linux.sh)." >&2
  exit 1
fi

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
url="https://github.com/netbirdio/netbird/releases/latest/download/getting-started.sh"

echo "NetBird domain: $NETBIRD_DOMAIN"
echo "Let's Encrypt contact: $NETBIRD_LETSENCRYPT_EMAIL"
echo "Downloading the official NetBird self-hosting quickstart..."
curl --fail --location --silent --show-error "$url" --output "$tmp"
echo "Starting official NetBird installer. Review its prompts and select the supported reverse-proxy mode."
bash "$tmp"
