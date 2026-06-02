#!/usr/bin/env bash
#
# Quick test — push a SAMPLE payload to your TRMNL plugin so you can see the
# layout on your device BEFORE wiring up the Pi cron job.
#
# Usage:
#   ./test-webhook.sh 'https://usetrmnl.com/api/custom_plugins/YOUR_PLUGIN_UUID'
#   ./test-webhook.sh '…URL…' sample-payload-alert.json   # preview the alert state
#
# Get the URL from: TRMNL dashboard → Plugins → your plugin → Webhook URL.

set -euo pipefail

URL="${1:?Pass your TRMNL Webhook URL as the first argument}"
PAYLOAD="${2:-sample-payload.json}"
DIR="$(cd "$(dirname "$0")" && pwd)"

curl -fsS -X POST "$URL" \
  -H "Content-Type: application/json" \
  -d @"$DIR/$PAYLOAD"

echo
echo "✓ Sent $PAYLOAD. Open the TRMNL web mirror or press the device button to force a refresh."
