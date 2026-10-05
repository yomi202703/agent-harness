#!/bin/bash
# Convert one workbook into the AI-readable artifact package.
#
# Thin wrapper over the xlsx-jsf CLI (~/harness/xlsx-jsf, or XLSX_JSF_HOME). It
# exists so the skill has one stable entry point and so a stale build cannot be
# used by accident: the bundle is rebuilt whenever a source file is newer than
# it. dist/ is gitignored upstream, so a fresh clone has no bundle at all until
# the first run here.
#
# Usage: xlsx_artifact.sh <file.xlsx|file.xlsm> [--out <dir>] [--force]
#   Without --out the package goes to data/<slug> under the working directory,
#   the slug being xlsx_primitives.sanitize_slug of the file name (spaces,
#   brackets and slashes to _, runs collapsed, 64 characters at most). A
#   directory that already holds files is refused unless --force is given.
# stdout: one JSON object describing the run: sheets (name, file, format, rows,
#         cols, recordedCells, shapes, comments), counts (with countGateOk),
#         unsupported, unrepresented, warnings, needsOriginal, exitCode.
# stderr: diagnostics.
# Exit 0 when nothing is unsupported, 1 when something is (the artifact is
# written either way and <dir>/manifest.md names the part), 2 when this wrapper
# refused before converting. A refusal prints ERROR and NEXT lines on stderr.
set -u
case "$0" in */*) HERE=$(cd "${0%/*}" && pwd) ;; *) HERE=$(pwd) ;; esac

refuse() { echo "ERROR: $1" >&2; echo "NEXT: $2" >&2; exit 2; }

INPUT="${1:-}"
[ -n "$INPUT" ] || refuse "no workbook given" "xlsx_artifact.sh <file.xlsx> [--out <dir>] [--force]"
[ -f "$INPUT" ] || refuse "workbook not found: $INPUT" "pass the path of an existing .xlsx or .xlsm file"
case "$INPUT" in
  *.xlsx|*.xlsm|*.XLSX|*.XLSM) : ;;
  *) refuse "not an .xlsx or .xlsm file: $INPUT" "this skill converts existing workbooks only; a .xls or .csv needs another route" ;;
esac
shift
OUT=""
FORCE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --out|-o) OUT="${2:-}"; [ -n "$OUT" ] || refuse "--out needs a directory" "pass --out <dir>, or omit it for data/<slug>"; shift 2 ;;
    --force) FORCE=1; shift ;;
    *) refuse "unknown argument: $1" "xlsx_artifact.sh <file.xlsx> [--out <dir>] [--force] takes nothing else" ;;
  esac
done
if [ -z "$OUT" ]; then
  command -v python3 >/dev/null 2>&1 || refuse "python3 not found on PATH" "install python3, or pass --out <dir> yourself"
  STEM=$(basename "$INPUT"); STEM="${STEM%.*}"
  SLUG=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from xlsx_primitives import sanitize_slug; print(sanitize_slug(sys.argv[2]))' "$HERE" "$STEM") \
    || refuse "could not derive the slug for $STEM" "pass --out <dir> yourself"
  OUT="data/$SLUG"
fi
if [ -d "$OUT" ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ] && [ -z "$FORCE" ]; then
  refuse "$OUT already holds files" "ask the owner whether to replace it, then rerun with --force, or pass another --out"
fi

command -v node >/dev/null 2>&1 || refuse "node not found on PATH" "install Node.js (brew install node); the converter is a node bundle"
REPO=${XLSX_JSF_HOME:-$HOME/harness/xlsx-jsf}
BUNDLE="$REPO/dist/cli.mjs"
[ -d "$REPO" ] || refuse "converter not found at $REPO" "clone xlsx-jsf there, or set XLSX_JSF_HOME to its checkout"

# Rebuild when the bundle is missing or older than any source file.
newest=$(find "$REPO/src" -name '*.ts' -newer "$BUNDLE" -print -quit 2>/dev/null)
if [ ! -f "$BUNDLE" ] || [ -n "$newest" ]; then
  echo "xlsx_artifact: building $REPO" >&2
  ( cd "$REPO" && npm run --silent build >&2 ) \
    || refuse "build failed in $REPO" "run npm install and npm run build there and read their output"
fi

node "$BUNDLE" artifact "$INPUT" --out "$OUT"
code=$?
if [ "$code" -ne 0 ]; then
  echo "NEXT: the converter exited $code; read $OUT/manifest.md before answering, it names the unsupported part or feature and says whether the original is needed" >&2
fi
exit "$code"
