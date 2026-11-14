#!/bin/bash
# Build the converter that xlsx_artifact.sh runs, outside the skill.
#
# Copies skills/xlsx-router/converter/ to a temporary directory and, there, runs
# npm ci, npm run build and npm prune --omit=dev. Only when all three succeed are
# the skill's converter/dist/ and converter/node_modules/ replaced with the
# temporary directory's, so the skill ends up holding, untracked, only the bundle
# and the runtime packages: the build tools never enter it, and one of them
# carries a SKILL.md that skillctl.py validate refuses inside a skill
# (docs/specs/fold-repos.md). On a failure the skill's dist/ and node_modules/
# are left as they were. The temporary directory is removed either way.
#
# Run it on a fresh machine and again after the converter's source changes.
#
# Usage: setup_converter.sh [--test]
#   --test  also runs the converter's own npm test after the build; a failing
#           test is a failure like the other three steps.
# stdout: nothing; npm's output and progress go to stderr.
# Exit 0 when the converter is built into the skill, 1 when a step failed,
# 2 on refusal. Failures print ERROR and NEXT lines on stderr.
set -u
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

WORK=$(mktemp -d "${TMPDIR:-/tmp}/xlsx-router-converter.XXXXXX") \
  || refuse "could not create a temporary directory" "check TMPDIR and free disk space"
trap 'rm -rf "$WORK"' EXIT
BUILD="$WORK/converter"

step() {
  echo "setup_converter: $*" >&2
  ( cd "$BUILD" && "$@" >&2 ) && return 0
  echo "ERROR: $* failed in $BUILD" >&2
  echo "NEXT: read the npm output above, fix the converter, and rerun $HERE/setup_converter.sh${TEST:+ --test}; the skill's dist/ and node_modules/ are unchanged" >&2
  exit 1
}

mkdir "$BUILD" || refuse "could not create $BUILD" "check TMPDIR and free disk space"
( cd "$CONVERTER" && tar -cf - --exclude ./node_modules --exclude ./dist . ) | ( cd "$BUILD" && tar -xf - ) \
  || refuse "could not copy $CONVERTER to $BUILD" "check TMPDIR and free disk space"

step npm ci
step npm run build
[ -z "$TEST" ] || step npm test
step npm prune --omit=dev

rm -rf "$CONVERTER/dist" "$CONVERTER/node_modules" \
  && mv "$BUILD/dist" "$CONVERTER/dist" \
  && mv "$BUILD/node_modules" "$CONVERTER/node_modules" \
  || { echo "ERROR: could not move the build into $CONVERTER" >&2
       echo "NEXT: rerun $HERE/setup_converter.sh; xlsx_artifact.sh refuses until dist/cli.mjs is there" >&2
       exit 1; }
echo "setup_converter: built $CONVERTER/dist/cli.mjs" >&2
