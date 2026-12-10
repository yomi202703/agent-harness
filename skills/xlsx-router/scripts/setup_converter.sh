#!/bin/bash
set -eu
case "$0" in */*) HERE=$(cd "${0%/*}" && pwd) ;; *) HERE=$(pwd) ;; esac
CONVERTER=$(cd "$HERE/../converter" && pwd)

refuse() { echo "ERROR: $1" >&2; echo "NEXT: $2" >&2; exit 2; }

TEST=""
case "${1:-}" in
  --help|-h) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  --test) TEST=1; shift ;;
  "") : ;;
  *) refuse "unknown argument: $1" "$HERE/setup_converter.sh [--test] takes nothing else" ;;
esac
[ $# -eq 0 ] || refuse "unknown argument: $1" "$HERE/setup_converter.sh [--test] takes nothing else"
command -v npm >/dev/null 2>&1 || refuse "npm not found on PATH" "install Node.js (brew install node, or brew bundle --file=harness/config/Brewfile)"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/xlsx-router-converter.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
BUILD="$WORK/converter"

step() {
  echo "setup_converter: $*" >&2
  ( cd "$BUILD" && "$@" >&2 ) && return 0
  echo "ERROR: $* failed in $BUILD" >&2
  echo "NEXT: read the npm output above, fix the converter, and rerun $HERE/setup_converter.sh${TEST:+ --test}; the skill's dist/ and node_modules/ are unchanged" >&2
  exit 1
}

mkdir "$BUILD"
( cd "$CONVERTER" && tar -cf - --exclude ./node_modules --exclude ./dist . ) | ( cd "$BUILD" && tar -xf - )

step npm ci
step npm run build
[ -z "$TEST" ] || step npm test
step npm prune --omit=dev

rm -rf "$CONVERTER/dist" "$CONVERTER/node_modules"
mv "$BUILD/dist" "$CONVERTER/dist"
mv "$BUILD/node_modules" "$CONVERTER/node_modules"
echo "setup_converter: built $CONVERTER/dist/cli.mjs" >&2
