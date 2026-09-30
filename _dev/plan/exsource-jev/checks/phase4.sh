#!/usr/bin/env bash
# Phase 4 validation — one disposable worker, live and on fixtures
#
# This file is the Validation body of Phase 4 of _dev/plan/exsource-jev.md. The plan carries
# the command and the expected tokens; the assertions and the reason each one is shaped the
# way it is live here, because a validation written out inside the plan is attack surface
# (grill-plan SKILL.md, the 200-line phase cap). Run it from any directory.
#
# Expected: the last line printed is `PHASE4-PASS`, or `PHASE4-PASS-FIXTURE-ARM` when the
# search came back empty on both phrasings — both are passes, and the exit status is 0 for
# each. Anything else, `PHASE4-FAIL` included, fails the phase.
#
# This is the one Validation in the plan that captures its token into a variable and branches
# with `case` instead of the `| tee /dev/stderr | grep -qx TOKEN && echo TOKEN2` form every
# other phase uses, and the reason is that this phase has more than one accepted outcome:
# `grep -qx SMOKE-OK` fails on `SMOKE-EMPTY`, and the failing `&&` list would then end the
# script under set-e on an outcome the retry below explicitly accepts. The `echo "$SMOKEOUT"`
# does the job `tee /dev/stderr` does elsewhere, and for the same reason: the one line that
# says whether this was `SMOKE-EMPTY`, or which of `moved` / `listshot` / `material` failed,
# reaches the executor either way.
#
# This smoke calls jevworker.py directly, so it produces material and a payload but no
# new.json and no adopted row; Phase 7 builds its own wired run rather than reusing it.
#
# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
set -e
S=$EXSOURCE_HOME/scripts
SHELF=~/Projects/exsource-shelf
JW=$(mktemp -t exsource-jw); QF=$(mktemp -t exsource-qf); CHK=$(mktemp -t exsource-chk)
python3 -m pytest -q $S/tests/test_jevworker.py
SMOKE=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
  --target smoke-jev-$(date +%H%M%S) --genre agent-harness --classes literature)
# the checker goes to a file rather than a heredoc, because the SMOKE-EMPTY branch below
# runs it a second time on a second query and a heredoc would have to be pasted twice
cat > "$CHK" <<'PY'
import json, os, pathlib, sys
p = json.load(open(sys.argv[1]))
root = pathlib.Path(os.path.expanduser('~/.local/state/exsource/material')) / sys.argv[2] / 'literature'
docs = p.get('docs') or []
# existence is not enough on its own: a material value that climbed out of the tree, or a
# body written as .txt, would satisfy an is_file() check and break both the merge jev that
# reads the tree and the 置き場は棚repoの外 the constraint sets. So every material value is
# also required to stay under `root` after resolution and to carry its declared suffix.
# `os.path.commonpath` and not `startswith`: a sibling directory whose name merely begins
# with the root's would pass a string test.
SUFFIX = {'body': '.md', 'shot': '.jpg', 'visit': '.visit.json', 'video': '.webm'}
def under_root(rel):
    q = (root / rel).resolve()
    return os.path.commonpath([str(q), str(root.resolve())]) == str(root.resolve())
mat_ok = all(
    under_root(v) and str(v).endswith(SUFFIX[k])
    for d in docs for k, v in (d.get('material') or {}).items()
    if k in SUFFIX and v)
# the movement arm of the Acceptance, asserted and not assumed: the log must carry a
# jev-browser call that exited 0. Without it this block could print PHASE4-PASS over
# material an earlier run left behind, never having looked at whether this run moved.
acl = pathlib.Path(sys.argv[3]) / 'api-calls.jsonl'
lines = [json.loads(l) for l in (acl.read_text().splitlines() if acl.exists() else [])
         if l.strip()]
moved = any(r.get('binary') == 'jev-browser' and r.get('exit') == 0 for r in lines)
# the list page's screenshot is the OTHER half of the movement Acceptance, and it is
# asserted by glob rather than by spelling the slug: the directory name is `slug(text,
# lang)` and the check has no business re-deriving it. `always` is what a run produces
# whatever the search returned; `found` is what it produces only when there were
# candidates. They are separated because the LIVE-EMPTY branch below is an accepted
# outcome of this phase and a single `ok` made it indistinguishable from a broken worker.
listshot = any(root.glob('*/list.jpg'))
always = mat_ok and moved and listshot
found = bool(docs) and all(
    (root / d['material']['body']).is_file()
    and (root / d['material']['shot']).is_file()
    and (root / d['material']['visit']).is_file()
    and isinstance(d.get('self-primary'), bool)
    # title is tested here because nothing downstream fails on an empty one: explain.md
    # would head the section with a bare canon key and the owner's report would carry it,
    # silently, as the name of the document.
    and isinstance(d.get('title'), str) and d['title'].strip()
    for d in docs)
print('SMOKE-OK' if always and found else
      'SMOKE-EMPTY' if always and not docs else
      'SMOKE-FAIL moved=%s listshot=%s docs=%d material=%s'
      % (moved, listshot, len(docs), mat_ok))
PY
echo '{"queries":[{"text":"jev typed decision model","lang":"en"}]}' > "$QF"
python3 $S/jevworker.py --source literature --question "typed decision model" \
  --queries "$QF" --run "$SMOKE" --run-dir "$SHELF/runs/$SMOKE" --out "$JW"
SMOKEOUT=$(python3 "$CHK" "$JW" "$SMOKE" "$SHELF/runs/$SMOKE")
echo "$SMOKEOUT"
# One empty search decides nothing, so the second attempt is taken here rather than left to
# the executor: a `SMOKE-EMPTY` means `always` held -- the worker moved and wrote its
# list.jpg -- and the list page returned nothing for that phrasing today. The retry uses a
# SECOND phrasing and a NEW run id. A new run because $CHK's `moved` arm reads the run's
# cumulative api-calls.jsonl and its `listshot` arm globs that run's material tree, and both
# are already satisfied by the first attempt: a second attempt into $SMOKE that never opened
# a browser would still print SMOKE-EMPTY and be counted as this branch's confirmation.
if [ "$SMOKEOUT" = SMOKE-EMPTY ]; then
  SMOKE2=$(python3 $S/run.py new --shelf $SHELF --question "typed decision model" \
    --target smoke-jev-$(date +%H%M%S)-b --genre agent-harness --classes literature)
  echo '{"queries":[{"text":"browser agent benchmark","lang":"en"}]}' > "$QF"
  python3 $S/jevworker.py --source literature --question "typed decision model" \
    --queries "$QF" --run "$SMOKE2" --run-dir "$SHELF/runs/$SMOKE2" --out "$JW"
  SECOND=$(python3 "$CHK" "$JW" "$SMOKE2" "$SHELF/runs/$SMOKE2")
  echo "$SECOND"
  # The two patterns are quoted, so the `|` in them is a literal separator and not `case`
  # alternation.
  case "$SMOKEOUT|$SECOND" in
    "SMOKE-EMPTY|SMOKE-OK")
      echo PHASE4-PASS; exit 0 ;;
    "SMOKE-EMPTY|SMOKE-EMPTY")
      # PHASE4-PASS-FIXTURE-ARM: both phrasings came back empty, so the phase passes on its
      # fixture arm -- the shape assertions are already decided by test_jevworker.py without
      # a network, and an acceptance that depends on what a search page returns on the day is
      # not machine-decidable in the sense this plan's validation rule requires. The
      # notes.md append lives inside this arm because it is only true here, and it names both
      # run ids as well as both queries: the second attempt has its own run, so "which two
      # attempts" is not answerable from one directory.
      echo "LIVE-EMPTY $(date +%F) $SMOKE jev typed decision model | $SMOKE2 browser agent benchmark" \
        >> "$SHELF/runs/$SMOKE/notes.md"
      echo PHASE4-PASS-FIXTURE-ARM; exit 0 ;;
    *)
      echo "PHASE4-FAIL first=$SMOKEOUT second=$SECOND"; exit 1 ;;
  esac
fi
case "$SMOKEOUT" in
  SMOKE-OK)    echo PHASE4-PASS ;;
  *)           echo PHASE4-FAIL; exit 1 ;;
esac
