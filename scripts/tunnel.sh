#!/usr/bin/env bash
# Expose the local Docker-compose server (port 3000) over a free HTTPS tunnel
# so phones on the same Wi-Fi/hotspot (or anywhere) can reach it — for demo
# day, or any time a real phone needs to hit a backend running on a laptop.
#
# Requires cloudflared (https://github.com/cloudflare/cloudflared). No
# account or key needed for a "quick tunnel".
set -euo pipefail

PORT="${1:-3000}"

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "cloudflared not found. Install it first:" >&2
  echo "  macOS:   brew install cloudflared" >&2
  echo "  Linux:   https://pkg.cloudflare.com/ (or download the binary from" >&2
  echo "           https://github.com/cloudflare/cloudflared/releases)" >&2
  exit 1
fi

echo "Starting a Cloudflare quick tunnel to http://localhost:${PORT} ..."
echo "Watch below for the https://*.trycloudflare.com URL — put that in the"
echo "Android app's server-address setting (first-run / settings screen)."
echo

exec cloudflared tunnel --url "http://localhost:${PORT}"
