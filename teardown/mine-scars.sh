#!/usr/bin/env bash
# mine-scars.sh — mechanical scar extraction for the teardown skill (mode B).
#
# Emits candidate "scar" sites: comment lines that reference a past failure,
# plus the code they guard. The skill (Claude) does the judgment — this script
# only casts the net. Deliberately over-includes; normalization filters noise.
#
# Usage:  mine-scars.sh <path> [context_lines]
#   <path>        repo dir, source file, or .app bundle (falls back to strings)
#   context_lines trailing code lines to capture after a scar (default 5)
#
# Output: one record per hit, blocks separated by a line of '----'.
#   <relpath>:<lineno>
#   <comment + following code lines>
set -euo pipefail

TARGET="${1:?usage: mine-scars.sh <path> [context_lines]}"
CTX="${2:-5}"
LEX="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scar-lexicon.txt"

# Build the alternation from the lexicon (skip comments/blanks).
PAT="$(grep -vE '^\s*#|^\s*$' "$LEX" | paste -sd '|' -)"
[ -n "$PAT" ] || { echo "empty lexicon" >&2; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }

# --- .app / binary target: fall back to strings ---------------------------
if [ -d "$TARGET" ] && [[ "$TARGET" == *.app ]]; then
  BIN="$(find "$TARGET/Contents/MacOS" -type f -perm -u+x 2>/dev/null | head -1)"
  [ -n "$BIN" ] || { echo "no macho in $TARGET" >&2; exit 1; }
  echo "# source: strings($BIN) — first-party/vendor NOT separable in a binary" >&2
  strings -n 16 "$BIN" 2>/dev/null \
    | grep -E '^\s*(//|#|\*|--)' \
    | grep -iE "$PAT" \
    | grep -viE 'node_modules|eslint|prettier|@ts-|SPDX|copyright' \
    | sed -E 's/^\s+//' | sort -u
  exit 0
fi
if [ -f "$TARGET" ] && ! file "$TARGET" | grep -qiE 'text|source|script'; then
  strings -n 16 "$TARGET" 2>/dev/null | grep -iE "$PAT" | sort -u
  exit 0
fi

# --- source tree: first-party only ----------------------------------------
# Exclude vendored / generated / minified so scars are the author's, not a dep's.
EXCLUDES=( node_modules vendor dist build out target .git .next .venv
           __pycache__ Pods Carthage .yarn coverage )
GLOBS=()
for d in "${EXCLUDES[@]}"; do GLOBS+=( --glob "!**/$d/**" ); done
GLOBS+=( --glob '!**/*.min.*' --glob '!**/*.map' --glob '!**/*.lock' )

emit() { # file lineno  -> print header + context, strip absolute prefix
  local f="$1" ln="$2" rel="${1#"$ROOT"/}"
  echo "----"
  echo "$rel:$ln"
  sed -n "${ln},$((ln + CTX))p" "$f"
}

if [ -d "$TARGET" ]; then ROOT="$TARGET"; else ROOT="$(dirname "$TARGET")"; fi

if have rg; then
  # -n line numbers, only comment-ish lines, case-insensitive lexicon match.
  rg -n --no-heading "${GLOBS[@]}" \
     -e "^\s*(//|#|\*|--|;|<!--).*($PAT)" -i "$TARGET" 2>/dev/null \
  | while IFS=: read -r file ln _; do emit "$file" "$ln"; done
else
  grep -rInE "^[[:space:]]*(//|#|\*|--|;).*($PAT)" "$TARGET" 2>/dev/null \
  | while IFS=: read -r file ln _; do
      case "$file" in *node_modules/*|*/dist/*|*/vendor/*|*.min.*) continue;; esac
      emit "$file" "$ln"
    done
fi
