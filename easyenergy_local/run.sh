#!/usr/bin/env sh
set -eu

INTERVAL="$(jq -r '.interval_seconds // 900' /data/options.json 2>/dev/null || echo 900)"

while true; do
  python3 /fetch.py || echo "easyEnergy fetch mislukt, volgende ronde opnieuw"
  sleep "${INTERVAL}"
done
