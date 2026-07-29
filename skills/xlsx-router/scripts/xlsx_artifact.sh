#!/bin/bash
# Convert one workbook into the AI-readable artifact package.
#
# Thin wrapper over the xlsx-jsf CLI. It exists so the skill has one stable
# entry point and so a stale build cannot be used by accident: the bundle is
# rebuilt whenever any source file is newer than it. `dist/` is gitignored
# upstream, so a fresh clone has no bundle at all until the first run here.
#
# Usage: xlsx_artifact.sh <file.xlsx> --out <dir>
# stdout: one JSON object describing the run. stderr: diagnostics.
# Exit 0 when nothing is unsupported, 1 when something is. Artifacts are
# written either way.
set -u

REPO=${XLSX_JSF_HOME:-$HOME/harness/xlsx-jsf}
BUNDLE="$REPO/dist/cli.mjs"

if [ ! -d "$REPO" ]; then
  echo "xlsx_artifact: converter not found at $REPO (set XLSX_JSF_HOME)" >&2
  exit 2
fi

# Rebuild when the bundle is missing or older than any tracked source file.
newest=$(find "$REPO/src" -name '*.ts' -newer "$BUNDLE" -print -quit 2>/dev/null)
if [ ! -f "$BUNDLE" ] || [ -n "$newest" ]; then
  echo "xlsx_artifact: building $REPO" >&2
  ( cd "$REPO" && npm run --silent build >&2 ) || {
    echo "xlsx_artifact: build failed" >&2
    exit 2
  }
fi

exec node "$BUNDLE" artifact "$@"
