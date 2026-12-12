#!/usr/bin/env bash
# Stop the demo server started by scripts/demo_up.sh.
set -euo pipefail

cd "$(dirname "$0")/.."

docker compose down
echo "Demo server stopped."
