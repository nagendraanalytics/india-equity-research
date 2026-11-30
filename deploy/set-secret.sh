#!/usr/bin/env bash
# Run ON THE SERVER as the ier user. Sets or replaces ONE value in ier-secrets and leaves every other
# value alone (create-secrets.sh replaces them all). Typing is hidden; nothing is written to a file.
#   deploy/set-secret.sh IER_WHATSAPP_TOKEN
#   deploy/set-secret.sh IER_WHATSAPP_PHONE_ID
#   deploy/set-secret.sh IER_SMTP_USER
#   deploy/set-secret.sh IER_SMTP_PASSWORD
# The jobs read the secret each time they start, so the next run uses the new value.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 SECRET_KEY" >&2; exit 2; }
case "$1" in
  IER_WHATSAPP_TOKEN|IER_WHATSAPP_PHONE_ID|IER_WHATSAPP_TEMPLATE|IER_SMTP_USER|IER_SMTP_PASSWORD|IER_SMTP_HOST|IER_SMTP_PORT|IER_SMTP_FROM|IER_FRED_API_KEY) ;;
  *) echo "Refusing: $1 is not one of the optional keys this script sets." >&2; exit 2 ;;
esac
read -r -s -p "Value for $1: " v; echo
[ -n "$v" ] || { echo "Value required." >&2; exit 1; }
b64=$(printf '%s' "$v" | base64 -w0)
kubectl -n ier patch secret ier-secrets --type merge -p "{\"data\":{\"$1\":\"$b64\"}}"
echo "$1 saved."
