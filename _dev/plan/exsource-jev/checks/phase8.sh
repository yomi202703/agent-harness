#!/usr/bin/env bash
# Phase 8 validation — Phase 8: the proving run — the owner's picks against what the run reached
#
# This file is the Validation body of Phase 8 of _dev/plan/exsource-jev.md.
# The plan carries the command and the expected token; the assertions and the
# reason each one is shaped the way it is live here, because a validation written
# out inside the plan is attack surface (grill-plan SKILL.md, the 200-line phase
# cap). Run it from any directory.
#
# Expected: the last line printed is `VERDICT-OK` and the exit status is 0.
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
S=~/.claude/skills/exsource/scripts
SHELF=~/Projects/exsource-shelf
TARGET=jev-proving
RUN="r-$(date +%Y%m%d)-$TARGET"        # run.py:1076, local date, from --target
# Q, GENRE and SINCE are the owner's, handed over when this phase starts. All three must be
# present: a run made under a question the picks were not assembled under proves nothing,
# and `new` requires the other two.
[ -n "$Q" ] && [ -n "$GENRE" ] && [ -n "$SINCE" ] \
  || { echo "VERDICT-FAIL: Q, GENRE and SINCE are required"; exit 1; }
export EXSOURCE_SOURCES=~/.claude/skills/exsource/reference/sources.json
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
    echo "VERDICT-HALFWAY: $RUN already ran wave 00. This script resumes only from the"
    echo "  owner-file pause. Inspect $SHELF/runs/$RUN, then either finish the remaining"
    echo "  run.py steps by hand from the sequence below, or start a fresh run with a new"
    echo "  --target. Do not re-issue run.py wave against this one: it advances the wave."
    exit 1
  fi
fi
if [ ! -f "$SHELF/runs/$RUN/owner-picks.json" ] || [ ! -f "$SHELF/runs/$RUN/x-leads.json" ]; then
  echo "VERDICT-PENDING: place owner-picks.json and x-leads.json in $SHELF/runs/$RUN,"
  echo "  then run this script again -- it will resume without repeating run.py new."
  exit 1
fi

# ---- stage 2: the sweep -----------------------------------------------------------------
python3 $S/verdict.py --shelf "$SHELF" --run "$RUN" --precheck
ORD=$(mktemp -t exsource-order); BASEQ=$(mktemp -t exsource-baseq); QF=$(mktemp -t exsource-queries)
W0=$SHELF/runs/$RUN/waves/00

python3 $S/run.py wave --shelf "$SHELF" --run "$RUN" >/dev/null
python3 $S/runhelp.py write-order --shelf "$SHELF" --run "$RUN" --wave 00 --out "$ORD"
python3 $S/run.py rank --shelf "$SHELF" --run "$RUN" --wave 00 --order "$ORD" >/dev/null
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
python3 $S/runhelp.py write-study --shelf "$SHELF" --run "$RUN" --wave 01
python3 $S/gate.py check study_present --shelf "$SHELF" --run "$RUN" \
  | tee /dev/stderr | grep -q '^PASS' \
  || { echo "VERDICT-FAIL: study_present did not PASS before qa"; exit 1; }
python3 $S/run.py qa --shelf "$SHELF" --run "$RUN" --wave 01 --stop --by planner \
  --reason "proving run: the four checks only" >/dev/null
python3 $S/run.py adopt --shelf "$SHELF" --run "$RUN" --wave 01 >/dev/null
python3 $S/gate.py all --shelf "$SHELF" --run "$RUN"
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
ok = (v['pass'] is True
      and all(v[k]['pass'] is True for k in
              ('one_merge_independent', 'two_main_unread', 'three_no_foreign_api'))
      and four['active'] is True and four['missed'] == []
      and four['reached'] == four['graded'] and four['graded'] > 0
      and copied)
print('VERDICT-OK' if ok else 'VERDICT-FAIL'
      + ' pass=%s' % v['pass']
      + ' missed=%s' % [m['url'] for m in four['missed']]
      + ' graded=%s reached=%s' % (four['graded'], four['reached'])
      + ' gaps-copied=%s' % copied)
sys.exit(0 if ok else 1)
PY
# The run directory report.sh needs, printed rather than left for the executor to rebuild: an
# earlier draft wrote the second Validation command with a literal <run-dir>, which is both a
# placeholder and shell redirection syntax. Same handoff shape as Phase 7's SMOKE-RUN line.
echo "VERDICT-RUN $SHELF/runs/$RUN"
