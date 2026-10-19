#!/usr/bin/env bash
# Run acceptance and record its fingerprint; --live disables reuse for outside
# state, --input adds a file dependency, and --force propagates through nested
# runners so landing always executes on the merged candidate.
set -uo pipefail
exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/receipt_run.py" "$@"
