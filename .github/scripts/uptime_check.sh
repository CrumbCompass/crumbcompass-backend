#!/usr/bin/env bash
# Checks that production answers and pushes a phone alert when that changes
# (STATUS I-5, I-7). Used by .github/workflows/uptime-*.yml.
#
#   CHECK_NAME   shown in the alert, e.g. "crumbcompass.dk website"
#   URLS         space-separated URLs; each must answer 2xx
#   MAX_TIME     seconds per attempt (default 30)
#   RETRIES      extra attempts, 15 s apart (default 2)
#   STATE_FILE   holds "up" or "down" from the previous run (missing = up)
#   NTFY_TOPIC   ntfy topic; empty = no alert, only a warning
#   NTFY_URL     ntfy server (default https://ntfy.sh)
#   RUN_URL      link opened when the alert is tapped
#
# Alerts only on a change: one push when it goes down, one when it is back,
# so an outage doesn't buzz the phone every few minutes. The job itself stays
# green (a red scheduled run would also email whoever last edited the cron).
set -uo pipefail

: "${CHECK_NAME:?}" "${URLS:?}" "${STATE_FILE:?}"
MAX_TIME=${MAX_TIME:-30}
RETRIES=${RETRIES:-2}
NTFY_URL=${NTFY_URL:-https://ntfy.sh}

failures=()
for url in $URLS; do
  code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$MAX_TIME" \
    --retry "$RETRIES" --retry-delay 15 --retry-all-errors -L "$url" 2>/tmp/curl.err)
  if [[ "$code" =~ ^2 ]]; then
    echo "up   $url ($code)"
  else
    echo "DOWN $url (${code:-000}: $(tr -d '\n' </tmp/curl.err))"
    failures+=("$url (HTTP ${code:-000})")
  fi
done

now=up
[ ${#failures[@]} -eq 0 ] || now=down
before=$(cat "$STATE_FILE" 2>/dev/null || echo up)
mkdir -p "$(dirname "$STATE_FILE")"
echo "$now" > "$STATE_FILE"
echo "state: $before -> $now"
echo "changed=$([ "$now" != "$before" ] && echo true || echo false)" >> "${GITHUB_OUTPUT:-/dev/null}"
[ "$now" != "$before" ] || exit 0

if [ -z "${NTFY_TOPIC:-}" ]; then
  echo "::warning::$CHECK_NAME is $now, but NTFY_TOPIC is not set, so no alert was sent"
  exit 0
fi
if [ "$now" = down ]; then
  title="DOWN: $CHECK_NAME"; prio=urgent; tags=rotating_light
  body="Not answering: ${failures[*]}"
else
  title="Back up: $CHECK_NAME"; prio=default; tags=white_check_mark
  body="Answering again."
fi
curl -sS --max-time 20 -o /dev/null -H "Title: $title" -H "Priority: $prio" -H "Tags: $tags" \
  ${RUN_URL:+-H "Click: $RUN_URL"} -d "$body" "$NTFY_URL/$NTFY_TOPIC" \
  || echo "::warning::Could not reach ntfy"
