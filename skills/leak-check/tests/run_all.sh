#!/bin/sh
# Approved guards plus the separate macOS read-only process boundary smoke.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
env PYTEST_ADDOPTS= PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -q --import-mode=importlib "$here/test_guards.py"
if [ "$(uname -s)" = Darwin ]; then
  python3 -B "$here/no_writes.py"
fi
