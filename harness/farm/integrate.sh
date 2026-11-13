#!/usr/bin/env bash
# The only route by which lane work enters main.
#
# A thin wrapper on purpose: the judgement lives in integrate.py where it can
# be tested, and this file exists so the route has one name that the guard
# rules and the docs can both point at.
#
#   harness/farm/integrate.sh <lane> [--repo <path>] [--check-only]
#
# Exit codes are integrate.py's: 0 ready or finished, 1 refused, 4 another
# landing holds the lock, 5 (--check-only) the lane conflicts with main,
# 6 the PR is merged but the lane's finish did not complete, 8 (--check-only)
# the configured remote's main could not be fetched: no verdict, 9 the lane's
# PR is not merged yet.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec python3 "$ROOT/harness/farm/integrate.py" "$@"
