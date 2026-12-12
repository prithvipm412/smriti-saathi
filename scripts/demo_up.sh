#!/usr/bin/env bash
# Demo-day one-shot: build+start the server in demo mode, wait for it to be
# healthy, then print (and QR-encode) the URL phones on the same hotspot
# should use. Pairs with scripts/demo_down.sh.
set -euo pipefail

cd "$(dirname "$0")/.."

PORT="${PORT:-3000}"
HEALTH_URL="http://localhost:${PORT}/api/health"

echo "Starting Smriti Saathi (APP_MODE=demo) ..."
APP_MODE=demo docker compose up -d --build

echo -n "Waiting for ${HEALTH_URL} "
for _ in $(seq 1 60); do
  if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
    echo " up."
    break
  fi
  echo -n "."
  sleep 1
done

if ! curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
  echo
  echo "Server did not become healthy within 60s. Check: docker compose logs app" >&2
  exit 1
fi

IP="$(ipconfig getifaddr en0 2>/dev/null || true)"
if [ -z "$IP" ]; then
  IP="$(ipconfig getifaddr en1 2>/dev/null || true)"
fi

if [ -z "$IP" ]; then
  echo
  echo "Could not detect a LAN IP on en0/en1 (not on a Wi-Fi/hotspot network?)." >&2
  echo "Set it manually, e.g.: PORT=3000 ./scripts/demo_up.sh, then check" >&2
  echo "'ipconfig getiflist' / System Settings > Wi-Fi for the right interface." >&2
  exit 1
fi

URL="http://${IP}:${PORT}"
echo
echo "=================================================================="
echo " Demo server is up: ${URL}"
echo " (note: native Android builds require HTTPS — use scripts/tunnel.sh"
echo "  instead of this LAN URL if testing from the APK, not a browser)"
echo "=================================================================="
echo

if command -v qrencode >/dev/null 2>&1; then
  qrencode -t ansiutf8 "$URL"
elif python3 -c "import qrcode" >/dev/null 2>&1; then
  python3 - "$URL" << 'PYEOF'
import sys
import qrcode

qr = qrcode.QRCode(border=1)
qr.add_data(sys.argv[1])
qr.print_ascii(invert=True)
PYEOF
else
  echo "(no QR code: install 'qrencode' (brew install qrencode) or the Python"
  echo " 'qrcode' package (pip install qrcode) for a scannable code next time.)"
  echo "Type the URL above into each phone's setup screen instead."
fi

echo
echo "Stop the demo with: scripts/demo_down.sh"
