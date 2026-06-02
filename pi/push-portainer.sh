#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Push this host's Portainer / Docker status to a TRMNL private-plugin webhook.
#
# Reads the LOCAL Docker daemon (the same containers Portainer manages) and POSTs
# a small JSON payload to TRMNL. Outbound-only — nothing is exposed to the net.
#
# Install on the Pi (pi@<pi-ip>):
#   sudo mkdir -p /opt/trmnl-portainer
#   sudo cp push-portainer.sh build_payload.py /opt/trmnl-portainer/
#   sudo chmod +x /opt/trmnl-portainer/push-portainer.sh
#   printf '%s' 'https://usetrmnl.com/api/custom_plugins/XXXXXXXX' \
#     | sudo tee /etc/trmnl-portainer-webhook >/dev/null
#   sudo chmod 600 /etc/trmnl-portainer-webhook
#   # then add the cron entry — see README.
#
# Config via env (all optional):
#   TRMNL_PORTAINER_WEBHOOK   webhook URL (else read from /etc/trmnl-portainer-webhook)
#   PORTAINER_HOST            header label    (default: `hostname`)
#   DISPLAY_TZ                tz for "Updated" (default: Europe/Berlin)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

URL="${TRMNL_PORTAINER_WEBHOOK:-}"
if [ -z "$URL" ] && [ -r /etc/trmnl-portainer-webhook ]; then
  URL="$(cat /etc/trmnl-portainer-webhook)"
fi
: "${URL:?No webhook URL. Set TRMNL_PORTAINER_WEBHOOK or write /etc/trmnl-portainer-webhook}"

HOST_LABEL="${PORTAINER_HOST:-$(hostname)}"
DISPLAY_TZ="${DISPLAY_TZ:-Europe/Berlin}"

# Use plain docker if we can reach the daemon, otherwise sudo (when the login user
# isn't in the docker group but has passwordless sudo).
if docker info >/dev/null 2>&1; then DOCKER="docker"; else DOCKER="sudo docker"; fi

ids="$($DOCKER ps -aq)"
if [ -n "$ids" ]; then
  body="$($DOCKER inspect $ids --format '{{json .}}' \
            | python3 "$HERE/build_payload.py" "$HOST_LABEL" "$DISPLAY_TZ")"
else
  body="$(: | python3 "$HERE/build_payload.py" "$HOST_LABEL" "$DISPLAY_TZ")"
fi

curl -fsS -X POST "$URL" -H 'Content-Type: application/json' -d "$body" >/dev/null

summary="$(printf '%s' "$body" | jq -r '.merge_variables | "\(.running)/\(.total) running, \(.unhealthy) unhealthy, \(.stopped) stopped"' 2>/dev/null || echo 'ok')"
echo "[$(date '+%F %T')] pushed: $summary"
