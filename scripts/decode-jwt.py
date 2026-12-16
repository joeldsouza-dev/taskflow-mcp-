#!/usr/bin/env python3
"""Debug-only JWT payload decoder; does not validate the signature."""

import base64
import json
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: scripts/decode-jwt.py <token>")

print("DEBUG ONLY: JWT payload (signature not checked)")
payload = sys.argv[1].split(".")[1]
payload += "=" * (-len(payload) % 4)
print(json.dumps(json.loads(base64.urlsafe_b64decode(payload)), indent=2))
