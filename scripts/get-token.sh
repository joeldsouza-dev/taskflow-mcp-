#!/usr/bin/env bash
set -euo pipefail

client_id="${1:?usage: scripts/get-token.sh <client-id>}"
curl --fail --silent --show-error \
  -u "${client_id}:${client_id}-secret" \
  -d grant_type=client_credentials \
  http://localhost:8080/realms/taskflow/protocol/openid-connect/token \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'
