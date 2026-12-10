#!/bin/sh

set -u
mode="${1:-}"

if [ "$mode" = "--staged" ]; then
  files="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)"
else
  files="$(printf '%s\n' "$@")"
fi
files="$(printf '%s\n' "$files" | sed '/^$/d')"
[ -z "$files" ] && { echo "detect: 対象ファイルなし"; exit 0; }

flist="$(mktemp)"
printf '%s\n' "$files" > "$flist"
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "detect: python 不在 ── skip"; rm -f "$flist"; exit 0; }

"$PY" "$(dirname "$0")/detector_rules.py" "$flist"
rm -f "$flist"
exit 0
