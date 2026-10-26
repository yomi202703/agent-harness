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
# stdout: validated package summary; --help describes its fields and reader.
# The full converter report, including warnings, is saved to report.json.
# stderr: diagnostics.
# Exit 0 for represented content, 1 for a usable package with gaps, 2 on refusal.
# Failures print ERROR and NEXT lines on stderr.
set -u
case "$0" in */*) HERE=$(cd "${0%/*}" && pwd) ;; *) HERE=$(pwd) ;; esac

refuse() { echo "ERROR: $1" >&2; echo "NEXT: $2" >&2; exit 2; }

if [ "${1:-}" = --help ] || [ "${1:-}" = -h ]; then
  cat <<HELP
Usage: xlsx_artifact.sh <file.xlsx|file.xlsm> [--out <dir>] [--force]
Convert one existing workbook; authoring/editing is not supported.
Default destination: data/<sanitized workbook stem> in the working directory.
Nonempty destinations require --force (caller obtains replacement authority).
XLSX_JSF_HOME selects the converter checkout; Node.js and python3 are required.
The bundle is rebuilt if missing/stale; npm must already be installed for builds.

Package: manifest.md, HTML or JSONL per sheet, JSONL .meta.json companions,
sidecar.json, media/, and validated report.json. All workbook sheets are checked.
stdout: JSON summary with absolute outDir, manifest, report, readerManifest
(null until --check-coverage writes _manifest.md for two or more sheets);
sheets (name/file/format/rows/cols/recordedCells/shapes/comments), counts,
files, warnings, unsupported/unrepresented (every name/reason), needsOriginal,
verdict, coverage (sampled, missing, next), exitCode (conversion outcome,
including unrepresented gaps). stderr ends with NEXT naming the unread sheets.
No cell values are included in this summary. The unabridged converter JSON is
saved to report.json. The manifest's verdict governs questions about gaps.

Read inventory: python3 $HERE/xlsx_read.py <package>
Read a slice:  python3 $HERE/xlsx_read.py <package> --sheet <name> [--offset N --limit N]
JSONL access is bounded to 200 records and 65536 characters per call; HTML and
metadata slices use at most 16384 characters. --section metadata reads JSONL
annotations/column index. Slice output contains source content for local use.
After sampling every sheet: python3 $HERE/xlsx_read.py <package> --check-coverage
With two or more sheets this writes _manifest.md; --relationships <file> adds
caller heuristic findings.
Coverage checks sampling, not exhaustive reading or semantic understanding.
Read a range of the original for a named gap:
  python3 $HERE/xlsx_read.py <file.xlsx> --sheet <name> --range A1:H20 [--include-merges]

Exit: 0 = represented; 1 = package usable but converter/gap verdict needs attention;
2 = refusal or invalid package. Failures print ERROR and NEXT on stderr. A refused
registration still prints the gap names and verdict on stdout and keeps the
converter JSON in converter-report.rejected.json.
HELP
  exit 0
fi

INPUT="${1:-}"
[ -n "$INPUT" ] || refuse "no workbook given" "$HERE/xlsx_artifact.sh <file.xlsx> [--out <dir>] [--force]"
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
    *) refuse "unknown argument: $1" "$HERE/xlsx_artifact.sh <file.xlsx> [--out <dir>] [--force] takes nothing else" ;;
  esac
done
command -v python3 >/dev/null 2>&1 || refuse "python3 not found on PATH" "install python3; package validation and bounded reading require it"
if [ -z "$OUT" ]; then
  STEM=$(basename "$INPUT"); STEM="${STEM%.*}"
  SLUG=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from xlsx_primitives import sanitize_slug; print(sanitize_slug(sys.argv[2]))' "$HERE" "$STEM") \
    || refuse "could not derive the slug for $STEM" "pass --out <dir> yourself"
  OUT="data/$SLUG"
fi
if [ -e "$OUT" ] && [ ! -d "$OUT" ]; then
  refuse "$OUT is not a directory" "pass an output directory, or omit --out"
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

# Invalidate only our generated reader records before an authorized replacement:
# a failed conversion must not leave a previous successful report readable.
if [ -d "$OUT" ]; then
  rm -f "$OUT/report.json" "$OUT/converter-report.rejected.json" "$OUT/.reader-coverage.json" "$OUT/_manifest.md" \
    || refuse "could not invalidate previous reader records" "choose a writable output directory"
fi
# Capture only the converter's summary, never sheet contents. Validate its
# declared exit against the actual process before publishing a reader report.
CONVERTER_REPORT=$(node "$BUNDLE" artifact "$INPUT" --out "$OUT")
code=$?
printf '%s\n' "$CONVERTER_REPORT" | python3 "$HERE/xlsx_read.py" "$OUT" --register "$INPUT" --converter-exit "$code"
exit "$?"
