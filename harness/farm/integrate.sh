#!/usr/bin/env bash
# The only route by which lane work enters main.
#
# A thin wrapper on purpose: the judgement lives in integrate.py where it can
# be tested, and this file exists so the route has one name that the guard
# rules and the docs can both point at.
#
#   harness/farm/integrate.sh <lane> [--repo <path>] [--check-only]
#
# Exit codes are integrate.py's: 0 ready or landed, 1 refused, 3 stale-ready,
# 4 another landing holds the lock, 5 the merge candidate failed (in --check-only,
# only a conflict or failing earlier-row acceptance), 6 landed but
# the lane's close (which a landing runs itself) did not finish.
# 7 means landed but reconciliation is incomplete; rerun with the same owner input.
# 8 (--check-only) means the configured remote's main could not be fetched: no verdict.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec python3 "$ROOT/harness/farm/integrate.py" "$@"
