#!/usr/bin/env bash
# Phase 1 install check — the two pinned npm packages are the ones on PATH.
#
# This is the verification half of Phase 1's install step in _dev/plan/exsource-jev.md.
# The plan carries the `npm i -g` line and this command; the assertions live here
# (grill-plan SKILL.md, the 200-line phase cap). Run it after the install.
#
# Expected: the last line printed is `INSTALL-OK` and the exit status is 0.
#
# Nothing is cloned, built or linked (G18). The three checks are what a later phase
# relies on: the version is the pinned one, both binaries are on PATH, and
# jevenv.jev_browser_is_pinned() -- the function every worker path consults -- agrees
# with the shell about which copy that is.

# Pinned, and proved rather than assumed. jev-browser 0.4.1's argument loop has no
# --version (measured 2026-09-24: the cases are --format, --max-chars, --max-steps,
# --max-seconds, --no-typing, --screenshot, --no-screenshot, --record, --help), so the
# version comes from the installed package.json and not from the CLI.
#
# ROOT is not `npm root -g` unconditionally: Phase 1's EACCES alternative installs the same
# two pinned packages under `--prefix ~/.claude/skills/exsource/vendor`, and a check that
# only ever read the global prefix would fail a correct fallback installation. The vendor
# tree is preferred when it exists, because that is also the tree `worker_env()` prepends to
# PATH on that arm, so the version this reads is the version that will run.
# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
VENDOR=$EXSOURCE_HOME/vendor/node_modules
if [ -d "$VENDOR/@jkudish/jev-browser" ]; then
  ROOT=$VENDOR
  # Choosing the vendor tree for the version read is not enough: `command -v` and
  # `jev_browser_is_pinned()` both resolve through PATH, and on a vendor-only install PATH has
  # no jev at all, so a correct fallback would fail its own check. worker_env() prepends this
  # directory on that arm (Phase 1's EACCES alternative); the check prepends it too, so the
  # binary it resolves is the binary a worker will run.
  PATH="$VENDOR/.bin:$PATH"; export PATH
else
  ROOT=$(npm root -g)
fi
for pkg in jevctl:0.2.3 @jkudish/jev-browser:0.4.1; do
  name=${pkg%:*}; want=${pkg##*:}
  got=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' \
          "$ROOT/$name/package.json") || { echo "INSTALL-FAIL: $name not installed"; exit 1; }
  [ "$got" = "$want" ] || { echo "INSTALL-FAIL: $name is $got, want $want"; exit 1; }
done
# On PATH. The executables are `jev` and `jev-browser`, NOT `jevctl` and `jev-browser`:
# jevctl@0.2.3's package.json declares `"bin": {"jev": "dist/cli.js"}` (measured 2026-09-25
# against the installed copy), so there is no `jevctl` executable and a loop that looked for
# one would reject every correct installation. The package name and the binary name differ,
# which is why the two loops above and below iterate different lists.
for bin in jev jev-browser; do
  command -v $bin >/dev/null || { echo "INSTALL-FAIL: $bin not on PATH"; exit 1; }
done
# And the copy PATH resolves must be the copy whose package.json was just read. Without this
# the two halves can disagree -- a shadowing jev earlier on PATH, or a stale global install
# beside a fresh vendor one -- and INSTALL-OK would certify a version nothing will run.
for bin in jev jev-browser; do
  real=$(python3 -c 'import pathlib,shutil,sys; w=shutil.which(sys.argv[1]);
print(pathlib.Path(w).resolve() if w else "")' "$bin")
  case "$real" in
    "$(cd "$ROOT" && pwd -P)"/*) ;;
    *) echo "INSTALL-FAIL: $bin resolves to $real, outside the tree read for its version ($ROOT)"
       exit 1 ;;
  esac
done
python3 -c 'import sys; sys.path.insert(0, "'"$EXSOURCE_HOME"'/scripts"); \
  import jevenv; sys.exit(0 if jevenv.jev_browser_is_pinned() else 1)' \
  || { echo "INSTALL-FAIL: jev_browser_is_pinned() is false"; exit 1; }
echo INSTALL-OK
