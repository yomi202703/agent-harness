#!/usr/bin/env bash
# Run a command and leave a receipt. The model saying "it passed" is not
# evidence; this file is. The tree id is in the receipt because a receipt that
# does not name the tree it certifies can be reused at a later, broken commit.
set -uo pipefail

OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="${2:-}"; shift 2 ;;
    --) shift; break ;;
    *) printf 'run.sh: unexpected argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done

if [ -z "$OUT" ] || [ $# -eq 0 ]; then
  printf 'run.sh: usage: run.sh --out <receipt.json> -- <command> [args...]\n' >&2
  exit 2
fi

STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
TREE="$(git rev-parse 'HEAD^{tree}' 2>/dev/null || printf '')"
"$@"
CODE=$?
FINISHED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# argv is handed to python as argv, never through a newline-delimited pipe: a
# pipe split an argument containing a newline into two list elements, so
# `prog $'a\nb'` and `prog a b` recorded the same receipt for different
# commands, and receipts.py compares argv for equality.
if python3 - "$OUT" "$CODE" "$STARTED" "$FINISHED" "$TREE" "$@" <<'PY'
import json
import sys
out, code, started, finished, tree = sys.argv[1:6]
import os
with open(out, "w", encoding="utf-8") as fh:
    json.dump({
        "argv": sys.argv[6:],
        "exit": int(code),
        "started_at": started,
        "finished_at": finished,
        "cwd": os.getcwd(),
        "tree": tree,
    }, fh, sort_keys=True)
    fh.write("\n")
PY
then
  exit "$CODE"
else
  printf 'run.sh: could not write receipt: %s\n' "$OUT" >&2
  exit 1
fi
