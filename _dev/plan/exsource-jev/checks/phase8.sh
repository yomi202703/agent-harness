#!/usr/bin/env bash
# Phase 8 validation — Phase 8: the proving run — the owner's picks against what the run reached
#
# This file is the Validation body of Phase 8 of _dev/plan/exsource-jev.md.
# The plan carries the command and the expected token; the assertions and the
# reason each one is shaped the way it is live here, because a validation written
# out inside the plan is attack surface (grill-plan SKILL.md, the 200-line phase
# cap). Run it from any directory.
#
# Expected: the last line printed is `VERDICT-OK` and the exit status is 0. Called with
# `--report <path>` it instead runs report.sh against the same run and its last line is
# `REPORT-OK`; that second form exists so the plan's second Validation command needs no captured
# variable -- a child script cannot assign one in its caller's shell, and an earlier draft's
# `"$RD"` was therefore never assigned by anything.
#
# Why it is shaped this way:
# Expected: `VERDICT-OK` is the **last line printed and the block's exit status is that
# python block's**. `four['graded'] > 0` is in the conjunction on purpose: an
# `owner-picks.json` in which every pick were `"none"` or `handed` would give an empty
# denominator, and an empty denominator passes vacuously. A proving run has at least one pick
# the table was expected to reach, or it proves nothing.
# The sweep is `run.py`'s subcommands in the order an ordinary run issues them, and every
# one of them is here because `run.py` requires it, not for symmetry:
#   * `cmd_wave` dies `QUERIES-MISSING waves/NN/queries.json` when that file is absent
#     (`run.py:1259`). `new` writes `waves/00/queries.json`, so wave 00 needs nothing; wave 01's
#     comes from `runhelp.py write-queries` -> `jevterms.py` -> `run.py queries`. Two bare
#     `wave` calls in a row therefore cannot work, and an earlier draft of this script had
#     exactly that.
#   * `next_wave_to_run` advances on the presence of a wave's `new.json` (`run.py:1046-1053`),
#     so `rank` and `qa` are not what advances the wave -- but `adopt` has no ranking or
#     explain sections without them, and `gate.py all` reads what adopt wrote.
#   * partners are chased inside the same `wave` call (`cmd_wave` `continue`s a partner before
#     `to_dispatch` and then chases it, `run.py:1283-1284`, `1467-1490`), so there is no third
#     wave call.
#
# It runs in two stages because the owner's two files land between them, and the second stage
# must NOT repeat `run.py new`: `cmd_new` dies `RUN-EXISTS <id>` when the run directory already
# exists (`run.py:1079`), so a script that always called `new` could be run exactly once and
# never resumed. The `[ -d ]` test is the stage selector, and `verdict.py --precheck` runs
# before the first wave so a pick naming a stubbed row costs nothing to discover (Escalation 2).
# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
S=$EXSOURCE_HOME/scripts
SHELF=~/Projects/exsource-shelf
HERE=$(cd "$(dirname "$0")" && pwd)   # the fixture suites sit beside this script
TARGET="${TARGET:-jev-proving}"        # overridable: the halfway recovery below needs a new one
# The Validation's report path, named once so the halfway recovery can print a command with no
# angle brackets in it. Phase 8's Targets fix this path; it is not a choice.
REPORT_PATH="_dev/plan/exsource-jev.verdict.md"
# `run.py new` derives `r-<local date>-<target>` (run.py:1076) and takes no --run, so the id is
# a function of the day it was created on. Both stages of this script, and the report stage
# possibly run the next day, must land on the SAME directory, so the id is RESOLVED rather than
# recomputed. `RUN=<run-id>` in the environment overrides the resolution outright and is the one
# answer that always works: TARGET cannot separate two runs that share it, and the halfway
# recovery below creates exactly that -- a second dated directory under a derived target, then a
# third. The ambiguity message names RUN for that reason.
#
# The two modes resolve DIFFERENTLY, and this is the round-43 draft's bug. The sweep wants the
# directory it is about to create or resume, so today's wins. The report wants the run that was
# GRADED, which is the one carrying verdict.json -- a sweep finished yesterday and a directory
# created today are both candidates for `r-<date>-<target>`, and only one of them has a verdict.
MODE=sweep
if [ "$1" = "--report" ]; then MODE=report; fi
# `--recover` resolves like the sweep on purpose: the run it must read the owner's two files out
# of is the halfway run under TARGET, not a graded one. It creates its own destination and never
# resolves it.
RUN=$(python3 - "$HOME/Projects/exsource-shelf" "$TARGET" "$MODE" "${RUN:-}" <<'RESOLVE'
import datetime, pathlib, sys
shelf, target, mode, override = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
if override:
    print(override)
    sys.exit(0)
runs = sorted(d.name for d in (shelf / "runs").glob("r-*-" + target) if d.is_dir())
if mode == "report":
    graded = [r for r in runs if (shelf / "runs" / r / "verdict.json").is_file()]
    if len(graded) == 1:
        print(graded[0])
        sys.exit(0)
    what = "no run" if not graded else "several runs"
    print("RESOLVE-%s %s under target %s carries verdict.json: %s"
          % ("NONE" if not graded else "AMBIGUOUS", what, target, " ".join(graded) or "(none)"),
          file=sys.stderr)
    sys.exit(1)
today = "r-%s-%s" % (datetime.date.today().strftime("%Y%m%d"), target)
if today in runs or not runs:
    print(today)
    sys.exit(0)
if len(runs) == 1:
    print(runs[0])
    sys.exit(0)
print("RESOLVE-AMBIGUOUS " + " ".join(runs), file=sys.stderr)
sys.exit(1)
RESOLVE
) || { echo "VERDICT-FAIL: could not pick one run under target $TARGET (see the RESOLVE- line above); name it with RUN=<run-id>"; exit 1; }
# ---- `phase8.sh --print-run`: the resolved directory, and nothing else ----------------------
# It exists so no other command has to recompute the run id. The halfway recovery below used to
# print a `cp` whose destination was `r-$(date +%Y%m%d)-<target>`, and if midnight fell between
# creating the recovery run and copying the owner's two files into it, that path named a directory
# that did not exist while the resolver was still correctly holding yesterday's.
if [ "$1" = "--print-run" ]; then echo "$SHELF/runs/$RUN"; exit 0; fi

# ---- `phase8.sh --recover`: carry a spent run's owner files into a fresh run -----------------
# The one recovery from a run this script cannot continue: a sweep that died after wave 00, or one
# that finished and failed a gate, which `set -e` ends before `verdict.py` writes anything. Both
# leave the owner's two hand-written files in a directory `run.py new` will refuse. It is a MODE
# this script executes, not a
# recipe it prints, and that is the whole point of it: three separate defects live in a printed
# recipe. A printed `TARGET=<derived>` is baked, so re-running the printed command re-selects the
# suffix already found occupied instead of advancing; at `-r99` a loop that stops on an occupied
# suffix makes "run it again" false with no executable alternative left; and a printed command that
# reaches `run.py new` only to find another session already created that run takes the resume
# branch instead, so it copies the owner's files into a stranger's directory. Here the suffix is
# advanced in a loop by this process, the destination is the directory THIS process created, and
# exhaustion is a named failure with an alternative.
if [ "$1" = "--recover" ]; then
  SRC=$SHELF/runs/$RUN
  [ -f "$SRC/waves/00/new.json" ] \
    || { echo "RECOVER-FAIL: $SRC has no waves/00/new.json, so it holds no owner files to carry; run this script with no argument"; exit 1; }
  # the owner's two files are hand-written evidence and are COPIED, never re-authored. A halfway
  # run that never reached them has nothing to carry over, and the ordinary pause already covers it.
  for f in owner-picks.json x-leads.json; do
    [ -f "$SRC/$f" ] \
      || { echo "RECOVER-FAIL: $SRC/$f is missing; there is nothing to carry over, so start a fresh run under a fresh TARGET instead"; exit 1; }
  done
  [ -n "$Q" ] && [ -n "$GENRE" ] && [ -n "$SINCE" ] \
    || { echo "RECOVER-FAIL: Q, GENRE and SINCE are required"; exit 1; }
  export EXSOURCE_SOURCES=$EXSOURCE_HOME/reference/sources.json
  # The suffix is the first one this process can CREATE, not the first that looks free: the glob
  # skips a suffix any dated run already sits under (`run.py new` would not refuse it -- the id
  # carries today's date, run.py:1076 -- and two dated runs under one target are exactly the
  # ambiguity the resolver above cannot break), and `RUN-EXISTS` (run.py:1079) advances past a
  # suffix another session took between the glob and the call. Any other failure from `new` stops
  # here rather than being read as an occupied suffix.
  NEXT=""
  n=2
  while [ "$n" -le 99 ]; do
    T="$TARGET-r$n"
    if [ -n "$(ls -d "$SHELF"/runs/r-*-"$T" 2>/dev/null)" ]; then n=$((n + 1)); continue; fi
    if out=$(python3 $S/run.py new --shelf "$SHELF" --question "$Q" --target "$T" \
                     --genre "$GENRE" --since "$SINCE" 2>&1); then
      echo "$out"; NEXT=$T; break
    fi
    echo "$out"
    case "$out" in
      *RUN-EXISTS*) n=$((n + 1)); continue ;;
      *) echo "RECOVER-FAIL: run.py new failed under target $T for a reason other than RUN-EXISTS"
         exit 1 ;;
    esac
  done
  if [ -z "$NEXT" ]; then
    echo "RECOVER-EXHAUSTED: every target from $TARGET-r2 to $TARGET-r99 is occupied under"
    echo "  $SHELF/runs, so this mode has no free name left. Recover under a fresh suffix base,"
    echo "  naming the halfway run outright so nothing has to be resolved:"
    echo ""
    echo "    Q=\"\$Q\" GENRE=\"\$GENRE\" SINCE=\"\$SINCE\" RUN=$RUN TARGET=$TARGET-b2 bash $0 --recover"
    echo ""
    echo "  Ninety-eight abandoned recovery runs is not a race; read one of them before spending"
    echo "  a ninety-ninth."
    exit 1
  fi
  # the destination is the directory this process just created, found by the glob that was empty
  # one line earlier -- not `r-$(date +%Y%m%d)-$NEXT`, which a midnight between the two would
  # point at nothing.
  DEST=$(ls -d "$SHELF"/runs/r-*-"$NEXT" 2>/dev/null)
  [ "$(printf '%s\n' "$DEST" | grep -c .)" = 1 ] && [ -d "$DEST" ] \
    || { echo "RECOVER-FAIL: run.py new reported success under $NEXT but runs/r-*-$NEXT does not name exactly one directory: $DEST"; exit 1; }
  # `set -e` is not in force yet (it is set further down, for the sweep), and this copy is the
  # whole point of the mode, so it is guarded twice: on cp's own status, and on both files being
  # readable JSON at the destination afterwards -- a partial copy that cp reported as success
  # would otherwise reach the sweep as a run whose owner files are truncated.
  cp "$SRC/owner-picks.json" "$SRC/x-leads.json" "$DEST"/ \
    || { echo "RECOVER-FAIL: could not copy the owner files into $DEST; it stays empty and no sweep was started"; exit 1; }
  if ! python3 - "$SRC" "$DEST" <<'CARRIED'
import json, pathlib, sys
src, dest = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
bad = []
for name in ("owner-picks.json", "x-leads.json"):
    a, b = src / name, dest / name
    try:
        if json.loads(a.read_text()) != json.loads(b.read_text()):
            bad.append("%s differs from the halfway run's copy" % name)
    except Exception as exc:                      # unreadable, truncated, or not JSON any more
        bad.append("%s: %s" % (name, exc))
print("CARRIED-OK" if not bad else "CARRIED-FAIL " + "; ".join(bad))
sys.exit(0 if not bad else 1)
CARRIED
  then
    echo "RECOVER-FAIL: the owner files did not arrive intact in $DEST"
    exit 1
  fi
  echo "RECOVER-INTO $DEST (owner files carried over from $SRC)"
  echo "RECOVER-REPORT after VERDICT-OK: TARGET=$NEXT bash $0 --report $REPORT_PATH"
  # `env -u RUN` because a RUN= override in this invocation names the HALFWAY run; left in place
  # it would send the sweep straight back into the directory this mode exists to leave behind.
  exec env -u RUN TARGET="$NEXT" Q="$Q" GENRE="$GENRE" SINCE="$SINCE" bash "$0"
fi

# ---- the report stage: `phase8.sh --report <path>` ------------------------------------------
# Run after main has written the report. It resolves the same RUN as the sweep did and hands
# report.sh the directory, so nothing has to survive between two shells.
if [ "$1" = "--report" ]; then
  [ -n "$2" ] || { echo "REPORT-FAIL: usage: phase8.sh --report <report path>"; exit 1; }
  [ -f "$SHELF/runs/$RUN/verdict.json" ] \
    || { echo "REPORT-FAIL: $SHELF/runs/$RUN has no verdict.json; run the sweep first"; exit 1; }
  python3 "$HERE/report-fixtures/run.py" >/dev/null \
    || { echo "REPORT-FAIL: the report fixtures do not pass, so report.sh is not trustworthy here."
         echo "  python3 $HERE/report-fixtures/run.py"
         exit 1; }
  exec bash "$HERE/report.sh" "$SHELF/runs/$RUN" "$2"
fi
# Q, GENRE and SINCE are the owner's, handed over when this phase starts. All three must be
# present: a run made under a question the picks were not assembled under proves nothing,
# and `new` requires the other two.
[ -n "$Q" ] && [ -n "$GENRE" ] && [ -n "$SINCE" ] \
  || { echo "VERDICT-FAIL: Q, GENRE and SINCE are required"; exit 1; }
export EXSOURCE_SOURCES=$EXSOURCE_HOME/reference/sources.json
set -e
python3 -m pytest -q $S/tests/test_verdict.py

# ---- stage 1: create the run, then stop for the owner's two files ----------------------
if [ ! -d "$SHELF/runs/$RUN" ]; then
  python3 $S/run.py new --shelf "$SHELF" --question "$Q" --target "$TARGET" \
    --genre "$GENRE" --since "$SINCE"
else
  # The directory exists. That is NOT by itself a resume: it may be this script's own stage-1
  # pause, or a failure part-way through stage 2, or another session's same-day jev-proving run.
  # All three used to take the same path and re-issue `run.py wave`, which advances to the NEXT
  # wave (`next_wave_to_run` keys on a wave's new.json, run.py:1046-1053) rather than resuming
  # the step that failed -- so a stage-2 failure silently graded a half-advanced run.
  #
  # First: it must be OUR run. question.json carries what `new` was given, so a directory made
  # under a different question, genre or since date is a different run wearing the same id.
  python3 - "$SHELF/runs/$RUN" "$Q" "$GENRE" "$SINCE" <<'OWN'
import json, pathlib, re, sys
q = json.loads((pathlib.Path(sys.argv[1]) / 'question.json').read_text())
_, want_q, want_genre, want_since = sys.argv[1:5]
# each field compared in the shape `cmd_new` stored it, not as a bare string: `genre` is
# csv_list(args.genre), i.e. a LIST (run.py:1086, :1090), and `since` is
# parse_since_value(args.since), a YYYY-MM-DD string or None (run.py:204-214, :1093). A
# string-to-list comparison would report every resumed run as foreign.
csv = [x.strip() for x in want_genre.split(',') if x.strip()]
since = want_since if re.fullmatch(r'\d{4}-\d{2}-\d{2}', want_since or '') else None
bad = {}
if (q.get('question') or '') != want_q:      bad['question'] = (q.get('question'), want_q)
if (q.get('genre') or []) != csv:            bad['genre'] = (q.get('genre'), csv)
if q.get('since') != since:                  bad['since'] = (q.get('since'), since)
print('OWN-OK' if not bad else 'OWN-FAIL this run was made under different inputs: %s' % bad)
sys.exit(0 if not bad else 1)
OWN
  # Second: it must be at the stage-1 pause and no further. A run that already has a wave 00
  # new.json was interrupted inside stage 2, and this script has no defined recovery for that:
  # report and stop, rather than advance a wave.
  if [ -f "$SHELF/runs/$RUN/waves/00/new.json" ]; then
    echo "VERDICT-HALFWAY: $RUN already has waves/00/new.json, so it is part-way through the"
    echo "  sweep and this script resumes only from the owner-file pause. Recover with:"
    echo ""
    # TARGET as well as RUN: `TARGET=x bash $0` is an assignment for THAT command only, so it
    # is not in this shell's environment for the printed line to inherit, and a recovery printed
    # without it would silently start a $TARGET-r<n> lineage under the default jev-proving.
    echo "    Q=\"\$Q\" GENRE=\"\$GENRE\" SINCE=\"\$SINCE\" TARGET=$TARGET RUN=$RUN bash $0 --recover"
    echo ""
    echo "  That mode creates the first free $TARGET-r<n> run itself, copies this run's"
    echo "  owner-picks.json and x-leads.json into the directory it created, and continues the"
    echo "  sweep in place; it prints the matching --report command before it does. RUN is named"
    echo "  outright so the recovery reads THIS run, whatever else lands under $TARGET meanwhile."
    echo "  Do not re-issue run.py wave against $RUN: it advances the wave rather than"
    echo "  retrying the step that failed. Keep $RUN on disk; it is the record of the failure."
    exit 1
  fi
fi
if [ ! -f "$SHELF/runs/$RUN/owner-picks.json" ] || [ ! -f "$SHELF/runs/$RUN/x-leads.json" ]; then
  echo "VERDICT-PENDING: place owner-picks.json and x-leads.json in $SHELF/runs/$RUN,"
  echo "  then run this script again -- it will resume without repeating run.py new."
  exit 1
fi

# ---- stage 2: the sweep -----------------------------------------------------------------
# named before anything is spent, so a reader of the log knows which directory was graded even
# if the sweep dies half-way. VERDICT-OK stays the last line printed, which is what the plan's
# Validation names; report.sh is reached through `phase8.sh --report <path>`, not through a
# variable this script would have to set in its caller's shell.
echo "VERDICT-RUN $SHELF/runs/$RUN"
python3 $S/verdict.py --shelf "$SHELF" --run "$RUN" --precheck
ORD=$(mktemp -t exsource-order); BASEQ=$(mktemp -t exsource-baseq); QF=$(mktemp -t exsource-queries)
W0=$SHELF/runs/$RUN/waves/00

python3 $S/run.py wave --shelf "$SHELF" --run "$RUN" >/dev/null
python3 $S/runhelp.py write-order --shelf "$SHELF" --run "$RUN" --wave 00 --out "$ORD"
python3 $S/run.py rank --shelf "$SHELF" --run "$RUN" --wave 00 --order "$ORD" >/dev/null
# No study guide for wave 00, and not an omission: `write_study` returns before writing
# anything when `wave_n == 0` (run.py:883-884, read 2026-09-27) and `check_study_present` skips
# every wave below 1 (gate.py:739-740), so a wave-00 write-study has no skeleton to fill and a
# wave-00 assertion would print `PASS waves 0` -- a pass over nothing. The contract is wave 01's.
python3 $S/run.py qa --shelf "$SHELF" --run "$RUN" --wave 00 --continue >/dev/null

# wave 01's queries.json, without which the second `wave` dies QUERIES-MISSING (run.py:1259)
python3 $S/runhelp.py write-queries --shelf "$SHELF" --run "$RUN" --wave 01 --out "$BASEQ"
python3 $S/jevterms.py --wave0 "$W0" --question "$Q" --base "$BASEQ" --out "$QF"
python3 $S/run.py queries --shelf "$SHELF" --run "$RUN" --wave 01 --file "$QF" >/dev/null

python3 $S/run.py wave --shelf "$SHELF" --run "$RUN" >/dev/null
python3 $S/runhelp.py write-order --shelf "$SHELF" --run "$RUN" --wave 01 --out "$ORD"
python3 $S/run.py rank --shelf "$SHELF" --run "$RUN" --wave 01 --order "$ORD" >/dev/null
# the study guide before qa, for the reason phase7.sh states at length: study_present is a
# registered gate check (gate.py:52, :839) whose complaints become non-blocking decisions once
# qa.md exists (gate.py:748-753), so `gate.py all` below would report an unfilled guide rather
# than fail on it. The proving run must not be the one place that contract goes unasserted.
# The fixture suites, run before the assertions they guard. They read no shelf and no run: the
# study suite extracts the STUDY heredoc below out of both phase scripts, asserts the two copies
# are identical except for their TAG line, and runs it over nine hand-written guides; the report
# suite does the same for report.sh over 27 hand-written reports. They are HERE rather than only
# in the audit trail because a suite no command runs is a suite a regression walks past.
python3 "$HERE/study-fixtures/run.py" >/dev/null \
  || { echo "VERDICT-FAIL: the study-guide fixtures do not pass. Which one, and why:"
       echo "  python3 $HERE/study-fixtures/run.py"
       exit 1; }
python3 $S/runhelp.py write-study --shelf "$SHELF" --run "$RUN" --wave 01
# `PASS waves [1-9]`, never a bare `PASS`. `check_study_present` returns `PASS, f"waves
# {checked}"` (gate.py:774) and `checked` counts only waves that are >= 1, carry non-word-only
# docs and are ranked (gate.py:739-744), so a run whose one graded wave was skipped for any of
# those reasons prints `PASS waves 0` and a bare grep calls that a pass.
python3 $S/gate.py check study_present --shelf "$SHELF" --run "$RUN" \
  | tee /dev/stderr | grep -qE '^PASS waves [1-9]' \
  || { echo "VERDICT-FAIL: study_present did not PASS over at least one wave before qa"; exit 1; }
# and the gate asks only for a `^## 節` section and 1..STUDY_MAX_QUESTIONS filled questions
# (gate.py:765-769). Two weaker drafts of this block are worth naming, because the division of
# labour here is not what either assumed. `run.py`'s own `write_study` already substitutes
# `{{wave}}`, `{{n}}`, `{{question}}`, `{{sources}}`, `{{sns_items}}` and, per cluster,
# `{{project}}`, `{{count}}`, `{{grades}}` and `{{keys}}` (run.py:912-943, read 2026-09-28). So
# asserting that the keys and the question appear tests `rank`, not `runhelp.py write-study`. What
# write-study actually fills is TEN: the nine `templates/study.md` still carries -- `{{criteria}}`,
# `{{shipped}}`, `{{numbers}}`, `{{proposal}}`, `{{off_axis}}` and `{{q1}}`..`{{q4}}`, of which
# q2..q4 are written empty -- plus `{{disposition}}`, which is in no template: run.py WRITES it
# into each SNS line as a literal (:930-932) and leaves it standing. A check for a remaining `{{`
# catches an unfilled one but passes an arbitrary constant, so three of the ten are read against
# the wave they claim to describe.
python3 - "$S" "$SHELF/runs/$RUN/waves/01" <<'STUDY'
TAG = "VERDICT-FAIL"
import pathlib, re, sys
S, wave = sys.argv[1], pathlib.Path(sys.argv[2])
sys.path.insert(0, S)
import json, gate                                        # noqa: E402  (after the path insert)
guides = sorted(wave.glob("study.*.md"))
if len(guides) != 1:
    print("%s one study.<lang>.md expected in %s, found %s"
          % (TAG, wave, [g.name for g in guides]))
    sys.exit(1)
text = guides[0].read_text()
live = [d for d in gate.study_docs(json.loads((wave / "new.json").read_text()).get("docs"))
        if not d.get("merged-into")]
claims = " ".join(str(d.get("claim") or "") for d in live)
shipped = " ".join(str((d.get("master") or {}).get("shipped") or "") for d in live)
bad = []

left = [i + 1 for i, ln in enumerate(text.splitlines()) if "{{" in ln]
if left:
    bad.append("placeholders left at lines %s" % left)

# rank's own substitutions must still be there: write-study may fill, never overwrite
gone = [d["key"] for d in live if d.get("key") and d["key"] not in text]
if gone:
    bad.append("keys run.py rank wrote are no longer in the guide: %s" % gone)

# {{proposal}}: one of the three words the template's own legend names, and nothing else
props = re.findall(r"^planner 案: *([^(\n]*)", text, re.M)
if not props:
    bad.append("no 'planner 案:' line, so no proposal was written")
off = [x for x in (p.strip() for p in props) if x not in ("採る", "落とす", "保留")]
if off:
    bad.append("proposals that are not one of 採る/落とす/保留: %r" % off)

# {{numbers}}: every fragment must be a substring of some live document's claim -- this is the
# one assertion that an arbitrary constant cannot satisfy
nums = [f.strip() for line in re.findall(r"^数字: *(.*)$", text, re.M)
        for f in re.split(r"[、,]", line) if f.strip()]
stray = [f for f in nums if f not in claims]
if stray:
    bad.append("数字 fragments in no document's claim: %r" % stray)

# {{shipped}}: same test against master.shipped, and empty is a legal answer
ships = [f.strip() for line in re.findall(r"^何を出したか: *(.*)$", text, re.M)
         for f in re.split(r"[、,\s]+", line) if f.strip()]
strayed = [f for f in ships if f not in shipped]
if strayed:
    bad.append("何を出したか entries in no document's master.shipped: %r" % strayed)

# at least Q1 answered, which is what _study_filled_questions counts (gate.py:699-713)
if not re.search(r"^Q1: *\S", text, re.M):
    bad.append("Q1 is empty, which gate.py:768 counts as zero filled questions")
if re.search(r"^Q1: *Q1:", text, re.M):
    # templates/study.md:28 is already `Q1: {{q1}}`, so a value carrying the label renders
    # `Q1: Q1: ...` and the non-empty test above passes it.
    bad.append("Q1 carries the label twice; the placeholder value must not repeat 'Q1: '")

print("STUDY-FILLED %s over %d live documents, %d proposals, %d 数字 fragments"
      % (guides[0].name, len(live), len(props), len(nums)) if not bad
      else "%s %s: %s" % (TAG, guides[0].name, "; ".join(bad)))
sys.exit(0 if not bad else 1)
STUDY
python3 $S/run.py qa --shelf "$SHELF" --run "$RUN" --wave 01 --stop --by planner \
  --reason "proving run: the four checks only" >/dev/null
python3 $S/run.py adopt --shelf "$SHELF" --run "$RUN" --wave 01 >/dev/null
# A BLOCK here ends the sweep before verdict.py runs, so this run gets no verdict.json at all.
# Printing the recovery command from inside the script is the point: `$0` resolves here and the
# four values are in hand, where the plan can only describe them.
python3 $S/gate.py all --shelf "$SHELF" --run "$RUN" || {
  echo "VERDICT-GATE-BLOCK: a gate check BLOCKed above, so this run has no verdict.json."
  echo "  Fix the code path that wrote what the gate named, then start the replacement run:"
  echo "  Q=\"$Q\" GENRE=\"$GENRE\" SINCE=\"$SINCE\" TARGET=$TARGET RUN=$RUN bash $0 --recover"
  exit 1; }
python3 $S/verdict.py --shelf "$SHELF" --run "$RUN"
python3 - "$SHELF/runs/$RUN" <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
v = json.loads((d / 'verdict.json').read_text())
picks = json.loads((d / 'owner-picks.json').read_text())
gaps = json.loads((d / 'table-gaps.json').read_text())
# the gap file is a copy, not a rewrite: exactly three keys, and the values are the owner's
# own strings. A gap entry that gained a field, or lost a character, means main wrote
# instead of moved -- which is the one thing the frame says this file must not be. Handed
# picks are excluded from gaps, so the expected set is built from `row == none` minus
# whatever verdict.json counted as handed.
by_url = {p['url']: p for p in picks if p['row'] == 'none'}
copied = (all(sorted(g) == ['site', 'url', 'why'] for g in gaps)
          and all(g['url'] in by_url
                  and g['site'] == by_url[g['url']]['site']
                  and g['why'] == by_url[g['url']]['why'] for g in gaps)
          and len(gaps) == v['four_picks']['gaps'])
four = v['four_picks']
# All FOUR checks, `four_picks` included. Asserting only the first three plus `missed == []`
# let an inconsistent verdict.json through: top-level pass true, no misses, and
# `four_picks.pass` false still printed VERDICT-OK, while a faithful report stated that fourth
# verdict as FAIL and still printed REPORT-OK -- the two commands disagreeing in silence.
ok = (v['pass'] is True
      and all(v[k]['pass'] is True for k in
              ('one_merge_independent', 'two_main_unread', 'three_no_foreign_api', 'four_picks'))
      and four['active'] is True and four['missed'] == []
      and four['reached'] == four['graded'] and four['graded'] > 0
      and copied)
print('VERDICT-OK' if ok else 'VERDICT-FAIL'
      + ' pass=%s four_picks.pass=%s' % (v['pass'], four.get('pass'))
      + ' missed=%s' % [m['url'] for m in four['missed']]
      + ' graded=%s reached=%s' % (four['graded'], four['reached'])
      + ' gaps-copied=%s' % copied)
sys.exit(0 if ok else 1)
PY

