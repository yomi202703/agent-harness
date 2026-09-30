#!/usr/bin/env bash
# Phase 2 validation — Phase 2: the jev rows and the query-url measurement
#
# This file is the Validation body of Phase 2 of _dev/plan/exsource-jev.md.
# The plan carries the command and the expected token; the assertions and the
# reason each one is shaped the way it is live here, because a validation written
# out inside the plan is attack surface (grill-plan SKILL.md, the 200-line phase
# cap). Run it from any directory.
#
# Expected: the last line printed is `PHASE2-PASS` and the exit status is 0.
#
# Why it is shaped this way:
# Expected: `PHASE2-PASS` is the **last line printed and the block's exit status is the row
# check's**. Both halves matter, and the order of the chain is what buys them. `--apply` is
# inside the chain rather than left to the alternatives below, because three verdicts are
# disposed of by that command and by nothing else — `login-wall` and `no-results` stub their
# row, and `window-ignored` rewrites its `query-url` and extends its `date.note` — so a run
# that measured and never applied would leave those rows exactly as they were measured
# The `verdicts:` block is a **measurement, not a gate**, and it now prints *before* the row
# check instead of after it: a printer left at the end would be the block's last command, so
# the block would exit 0 on a `ROWS-FAIL` and an executor reading `$?` would call a failed
# phase passed. This block carries no `set -e` — adding one would abort on the first
# `login-wall`, which is a planned outcome — so the `&&` chain is the whole of its control
# flow and the last link in it has to be the gate.

# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
S=$EXSOURCE_HOME/scripts
OUT=$(mktemp -t exsource-qurl)
python3 -m pytest -q $S/tests/test_sources.py $S/tests/test_measure.py \
  && python3 $S/measure.py --out "$OUT" \
  && python3 $S/measure.py --apply "$OUT" \
  && { echo "verdicts:"; python3 -c "
import json,sys
for r in json.load(open('$OUT')): print(' ', r['id'], r['verdict'], r.get('status'))"; } \
  && python3 - "$OUT" <<'PY' | tee /dev/stderr | grep -qx ROWS-OK && echo PHASE2-PASS
import json, os, pathlib, sys
EX = pathlib.Path(os.environ['EXSOURCE_HOME'])
rows = json.load(open(sys.argv[1]))
src = json.load(open(EX / 'reference/sources.json'))
TAIL = 'Read only: do not log in, do not post, do not submit a form.'
jev = [r for r in src if r.get('bind') == 'jev']
active = [r for r in jev if r.get('status') == 'active']
partner = [r for r in jev if r.get('status') == 'partner']
need = ('query-url', 'query-url-alt', 'jev-task', 'jev-task-doc', 'candidates',
        'record', 'wave')
missing = [r['id'] for r in active if any(k not in r for k in need)]
# `k in r` and not `r.get(k) is not None`: the partner contract is the keys PRESENT
# carrying null, and a `.get(...) is not None` test passes an absent key, which is the
# one shape Phase 4 step 4 crashes on (`row["record"]`, KeyError).
missing += [r['id'] for r in partner
            if not r.get('jev-task-doc') or 'record' not in r or 'wave' not in r
            or 'query-url' not in r or r['query-url'] is not None
            or 'jev-task' not in r or r['jev-task'] is not None]
tailless = [r['id'] for r in jev
            for k in ('jev-task', 'jev-task-doc')
            if r.get(k) and not str(r[k]).rstrip().endswith(TAIL)]
unmeasured = sorted({r['id'] for r in active} - {x['id'] for x in rows})
overmeasured = sorted({x['id'] for x in rows} & {r['id'] for r in partner})
by_id = {r['id']: r for r in src}
live = [r for r in src if r.get('status') in ('active', 'partner')]
badwave = sorted(r['id'] for r in live if r.get('wave') not in (0, 1))
wave0 = sorted(r['id'] for r in live if r.get('wave') == 0)
x, rd = by_id.get('community-x', {}), by_id.get('community-reddit', {})
sns = []
# Both SNS rows are stubs and both are asserted as such, because a row left `active` by a
# half-applied edit would be dispatched: one to a login wall, the other to a page that
# destroys the execution context (G19).
if x.get('status') != 'stub' or not str(x.get('skip-reason') or '').startswith('owner-supplies-x-leads'):
    sns.append('community-x')
if rd.get('status') != 'stub' or not rd.get('skip-reason'):
    sns.append('community-reddit')
# G17 and G20 took two field names out of the vocabulary, so the assertion is that
# *nothing* carries them. A row that still did would be one an executor half-migrated, and
# it would ask jev-browser for a flag the stock build has not got.
gone = sorted(r['id'] for r in src if 'storage-state' in r or 'headed' in r)
ok = (not missing and not tailless and not unmeasured and not overmeasured
      and not badwave and wave0 == ['shelf', 'web-chatgpt'] and not sns
      and not gone)
print('ROWS-OK' if ok else f'ROWS-FAIL missing={missing} tailless={tailless}'
      f' unmeasured={unmeasured} overmeasured={overmeasured} badwave={badwave}'
      f' wave0={wave0} sns={sns} stale-fields={gone}')
PY
