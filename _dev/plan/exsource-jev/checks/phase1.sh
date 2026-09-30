#!/usr/bin/env bash
# Phase 1 validation — Phase 1: the jev runtime and its fence
#
# This file is the Validation body of Phase 1 of _dev/plan/exsource-jev.md.
# The plan carries the command and the expected token; the assertions and the
# reason each one is shaped the way it is live here, because a validation written
# out inside the plan is attack surface (grill-plan SKILL.md, the 200-line phase
# cap). Run it from any directory.
#
# Expected: the last line printed is `PHASE1-PASS` and the exit status is 0.
#
# Why it is shaped this way:
# Expected: the last line of output is `PHASE1-PASS`. Any other outcome, including a
# `FENCE-FAIL` line, fails the phase.

# The tree under test is the one THIS SCRIPT lives in, not the installed skill.
# $HOME/.claude/skills is a symlink into the main tree, so a $HOME default makes a
# check run from a farm lane worktree validate a tree nobody changed -- measured
# 2026-09-30, it cost the first grill-exec phase (d-ah-20260930-210728). An explicit
# EXSOURCE_HOME still wins, for a run against a tree this script is not inside.
: "${EXSOURCE_HOME:=$(cd "$(dirname "$0")/../../../.." && pwd)/skills/exsource}"
export EXSOURCE_HOME
[ -d "$EXSOURCE_HOME" ] || { echo "FAIL: no exsource tree at $EXSOURCE_HOME"; exit 1; }
S=$EXSOURCE_HOME/scripts
python3 -m pytest -q $S/tests/test_jevenv.py \
  && OPENROUTER_API_KEY=sk-or-x ANTHROPIC_API_KEY=sk-ant-x GH_TOKEN=x \
     JEV_BROWSER_TYPE_API_KEY=x JEV_PASSWORD_X=x JEV_BROWSER_HEADED=1 python3 -c "
import sys; sys.path.insert(0, '$EXSOURCE_HOME/scripts')
import jevenv
e = jevenv.worker_env()
bad = sorted([k for k in jevenv.STRIP_KEYS if k in e]
             + [k for k in e if k.startswith(jevenv.STRIP_PREFIXES)])
pre = jevenv.preflight()
# G3: the key must be exported under EVERY name in KEY_NAMES, all equal and non-empty.
# One arm and not two, because `preflight()` has already returned [] two lines below and
# preflight only returns [] when a KEY_NAMES name is set in the environment: a key that
# resolves from the keychain alone is a BLOCKING reason there, not an accepted source.
# That is not this plan's preference, it is jev-browser's: `dist/provider.js:18` (read
# 2026-09-24) throws `JEV_PROVIDER=typesafe but TYPESAFE_API_KEY is not set.`, and
# `dist/cli.js:62` states `Environment: TYPESAFE_API_KEY required`. The `jev` CLI reads
# the keychain itself; the browser does not, and this plan's workers are the browser.
# An earlier draft accepted a keychain-only configuration here, which passed the fence on
# a machine where no worker could have run.
import os
vals = {n: e.get(n) for n in jevenv.KEY_NAMES}
keyed = all(vals[n] for n in jevenv.KEY_NAMES) and len(set(vals.values())) == 1
# G18: PATH must be the pinned stock 0.4.1, and the check reads the package.json above
# the resolved binary rather than asking the CLI, which has no --version.
flag = jevenv.jev_browser_is_pinned()
# G20: headed stays off even though JEV_BROWSER_HEADED=1 is set in this very shell — that
# is what STRIP_KEYS is for, and it is the whole of the test now that no row asks for a
# window. A worker_env that merely copied the environment through would fail here.
headed_off = 'JEV_BROWSER_HEADED' not in e
# the endpoint split, both arms. A worker_env that accepted base_url and dropped it, or a
# merge_base_url that always returned None, would leave Phase 1's Apple-silicon route
# quietly sending every merge call to the hosted endpoint while this fence still printed
# PHASE1-PASS -- the same shape of miss the headed check above exists to close.
# `TYPESAFE_BASE_URL` is deliberately compared against the calling shell's own value and
# not against absence: the vLLM local route exports it, so absence is not the contract.
_before = os.environ.get('TYPESAFE_BASE_URL')
url_off = jevenv.worker_env(base_url=None).get('TYPESAFE_BASE_URL') == _before
url_on = jevenv.worker_env(
    base_url='http://127.0.0.1:3000').get('TYPESAFE_BASE_URL') == 'http://127.0.0.1:3000'
os.environ.pop('EXSOURCE_JEV_MERGE_BASE_URL', None)
mbu_off = jevenv.merge_base_url() is None
# the empty string is its own arm, because it is the one a bare os.environ.get() gets
# wrong: an exported-but-empty variable is how a shell leaves a name behind, and `''` as
# an endpoint is not None -- it is a base url of nothing, which fails at the first call
# rather than falling back to the hosted one.
os.environ['EXSOURCE_JEV_MERGE_BASE_URL'] = ''
mbu_empty = jevenv.merge_base_url() is None
os.environ['EXSOURCE_JEV_MERGE_BASE_URL'] = 'http://127.0.0.1:3000'
mbu_on = jevenv.merge_base_url() == 'http://127.0.0.1:3000'
os.environ.pop('EXSOURCE_JEV_MERGE_BASE_URL', None)
endpoint = url_off and url_on and mbu_off and mbu_empty and mbu_on
# and the log line must carry exactly its five keys. Round-tripped through a throwaway run
# dir rather than read off the signature: log_call is the only record of every jev-browser
# and jev call, and Phase 8's check 3 (no foreign api call) reads nothing else. A log_call
# still writing a sixth `headed` field would mean this phase was edited and its caller was
# not -- G19 retired the row that field existed to report on.
import json, pathlib, tempfile
rd = pathlib.Path(tempfile.mkdtemp())
jevenv.log_call(rd, 'jev-browser', ['jev-browser', 'run'], 0.1, 0)
# the line must carry exactly the five keys and no sixth: a log_call still writing a
# `headed` field would mean this phase was edited and its caller was not.
logged = sorted(json.loads(
    (rd / 'api-calls.jsonl').read_text().splitlines()[0]).keys()) \
         == ['argv', 'binary', 'exit', 'seconds', 'ts']
ok = (bad == []) and e.get('JEV_PROVIDER') == 'typesafe' and pre == [] and keyed and flag \
     and headed_off and logged and endpoint
print('FENCE-OK' if ok else 'FENCE-FAIL leaked=' + ','.join(bad)
      + ' keynames=' + ('ok' if keyed else 'MISSING') + '/env'
      + ' pinned=' + ('ok' if flag else 'NOT-0.4.1')
      + ' headed=' + ('ok' if headed_off else 'LEAKED')
      + ' logged=' + ('ok' if logged else 'LOG-KEYS-WRONG')
      + ' endpoint=' + ('ok' if endpoint else
                        'off:%s on:%s mbu_off:%s mbu_empty:%s mbu_on:%s'
                        % (url_off, url_on, mbu_off, mbu_empty, mbu_on))
      + ' preflight=' + '; '.join(pre))
" | tee /dev/stderr | grep -qx FENCE-OK && echo PHASE1-PASS
