#!/usr/bin/env bash
# The only route by which lane work enters main.
#
# A thin wrapper on purpose: the judgement lives in integrate.py where it can
# be tested, and this file exists so the route has one name that the guard
# rules and the docs can both point at.
#
#   harness/farm/integrate.sh <lane> [--repo <path>] [--check-only]
#
# See integrate.py for exit codes.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec python3 "$ROOT/harness/farm/integrate.py" "$@"
