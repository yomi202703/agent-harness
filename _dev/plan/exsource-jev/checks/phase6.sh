#!/usr/bin/env bash
# Phase 6 validation — Phase 6: claim-level merge — deduplication by what is said, not by where it lives
#
# This file is the Validation body of Phase 6 of _dev/plan/exsource-jev.md.
# The plan carries the command and the expected token; the assertions and the
# reason each one is shaped the way it is live here, because a validation written
# out inside the plan is attack surface (grill-plan SKILL.md, the 200-line phase
# cap). Run it from any directory.
#
# Expected: the last line printed is `PHASE6-PASS` and the exit status is 0.
#
# Why it is shaped this way:
# Expected: the last line of output is `PHASE6-PASS`. The second `cluster` call over the
# reversed input is what makes the survivor rule's totality checkable rather than asserted.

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
python3 -m pytest -q $S/tests/test_merge.py
python3 - <<'PY' | tee /dev/stderr | grep -qx MERGE-OK && echo PHASE6-PASS
import json, os, pathlib, sys, tempfile
EX = pathlib.Path(os.environ['EXSOURCE_HOME'])
sys.path.insert(0, str(EX / 'scripts'))
import merge
docs = json.load(open(EX / 'scripts/tests/fixtures/merge-cluster.json'))['docs']
import canon
# a throwaway run dir: cluster logs its jev calls to <run_dir>/api-calls.jsonl and the
# fixture run must not write into the shelf
rdir = pathlib.Path(tempfile.mkdtemp())
# the fixture's bodies are planted under the run's real material root first, so the
# stage-3 second call reads a file instead of taking the read-body: false path. Planting
# them is what makes `unclear` a covered branch here rather than an untested one, and the
# run id is a fixture id, so nothing of a real run is touched.
import jevenv, shutil
FIXB = (EX / 'scripts/tests/fixtures/merge-bodies')
for d in docs:
    rel = (d.get('material') or {}).get('body')
    if not rel:
        continue
    dst = jevenv.material_dir('r-fixture-jev', d['source']) / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXB / pathlib.Path(rel).name, dst)
out, _stats = merge.cluster(docs, 'r-fixture-jev', rdir)
by_url = {d['url']: d for d in out}
live = [d for d in out if not d.get('merged-into')]
# a FRESH load for the reversed run. `merge.cluster` returns the same objects it was
# handed, mutated in place (Phase 7 depends on exactly that), so re-clustering `docs`
# would re-cluster documents that already carry `merged-into` and `merge-evidence` from
# the call above, and the comparison would prove nothing about input order.
rev_in = json.load(open(EX / 'scripts/tests/fixtures/merge-cluster.json'))['docs']
rev, _ = merge.cluster(list(reversed(rev_in)), 'r-fixture-jev', rdir)
stable = sorted(d['url'] for d in live) == sorted(
    d['url'] for d in rev if not d.get('merged-into'))
# the fixture names the three things Acceptance claims, so each is asserted by name
e = json.load(open(EX / 'scripts/tests/fixtures/merge-cluster.json'))['expect']
worded_a, worded_b = e['same-claim']
cjk_a, cjk_b = e['cjk']
rep_entries = merge.report(out)
cjk_surv = [d for d in (by_url[cjk_a], by_url[cjk_b]) if not d.get('merged-into')]
checks = {
    'count': len(live) == 5,
    'stable': stable,
    # G12's skip, decided here and not in prose. Three things at once, because any one of
    # them alone passes on a broken implementation: the pair must NOT fold, the survivor
    # must carry the marker, and `merge.report` must have copied it onto its entry -- the
    # carrier added in round 37 is worthless if nothing reads it back out.
    'cjk-skipped': (len(cjk_surv) == 2
                    and all(d.get('merge-skipped') == 'cjk' for d in cjk_surv)
                    and all(any(x.get('survivor') == canon.key(d['url'])
                                and x.get('skipped') == 'cjk' for x in rep_entries)
                            for d in cjk_surv)),
    'pointer-folds': by_url[e['pointer']].get('merged-into') == canon.key(e['primary']),
    # BOTH pointers, and the survivor's merged-from carrying both keys. The fixture has two
    # documents whose terminal-url is the primary's url, so a fold that ASSIGNS merged-from
    # per pointer instead of appending to it passes 'pointer-folds' above -- the last pointer
    # wins and the first is silently forgotten. Phase 8's reach test (d) reads merged-from,
    # so a lost key there is a pick the run reached and is scored as having missed.
    'pointer-folds-both': (
        lambda prim: sorted(prim.get('merged-from') or []) == sorted(
            canon.key(d['url']) for d in out
            if d.get('terminal-url') and canon.key(d['terminal-url']) == canon.key(e['primary'])
        ) and len(prim.get('merged-from') or []) == 2
    )(by_url[e['primary']]),
    'same-claim': (by_url[worded_b].get('merged-into') == canon.key(worded_a)
                   or by_url[worded_a].get('merged-into') == canon.key(worded_b)),
    # the fold is half of it. Acceptance also requires the survivor to record WHY, as a
    # merge-evidence row scored `same` for the folded key -- a cluster that folded the
    # pair and wrote `unclear`, or wrote no row at all, would pass 'same-claim' and ship
    # a merge no later reader could check. This is done_criteria (1)'s evidence, not its
    # bookkeeping.
    'same-evidence': any(
        ev.get('score') == 'same'
        and ev.get('key') in (canon.key(worded_a), canon.key(worded_b))
        for d in live
        for ev in (d.get('merge-evidence') or [])),
    # `independent` is the field Phase 8's check (1) is decided on, and nothing else in
    # this plan asserts it. The fixture's same-claim pair is two differently-worded
    # documents whose bodies cite no url in common, so its stage-3 row must carry
    # stage 3 AND independent true. An implementation that wrote the field from a
    # `source-urls` key documents do not have would compare two empty sets, answer true
    # for every pair, and satisfy done_criteria (1) without ever demonstrating it --
    # so the negative below is asserted too: the pointer pair folded at stage 2 must
    # carry independent false, which a blanket-true implementation cannot do.
    'independent': any(
        ev.get('stage') == 3 and ev.get('independent') is True
        and ev.get('key') in (canon.key(worded_a), canon.key(worded_b))
        for d in live
        for ev in (d.get('merge-evidence') or [])),
    # `all` over an empty sequence is True, so this arm must first require that the rows
    # EXIST. The fixture's pointer/primary cluster folds at stage 1 or 2 by construction
    # (a url relation), so an implementation that wrote no evidence row for it at all, or
    # wrote every row as stage 3, would otherwise satisfy a vacuous `all` and print
    # MERGE-OK -- the same shape of too-easy test as the blanket-true case above, one
    # step further in.
    'independent-negative': (
        lambda rows: bool(rows) and all(ev.get('independent') is False for ev in rows)
    )([ev for d in live for ev in (d.get('merge-evidence') or [])
       if ev.get('stage') in (1, 2)]),
    'unmerged': (not by_url[e['unmerged']].get('merged-into')
                 and by_url[e['unmerged']].get('merged-from') == []),
    # the run_dir argument is only worth having if the calls actually land in it: the
    # fixture's same-claim pair is a stage-3 jev match by construction, so at least one
    # jev line must be in the throwaway log. Without this a cluster that ignored the
    # argument and called jev outside worker_env prints MERGE-OK and takes the G3 hole
    # the argument was added to close.
    'logged': any(json.loads(l).get('binary') == 'jev'
                  for l in (rdir / 'api-calls.jsonl').read_text().splitlines()
                  if l.strip()) if (rdir / 'api-calls.jsonl').is_file() else False,
}
# Two groups, because they are decided by different things. The code checks must hold on
# every run: stages 1 and 2 make no jev call at all, so `pointer-folds`, `unmerged` and
# `logged` are this phase's implementation and nothing else. The other four all turn on a
# live `jev match` answer over the fixture's two differently-worded claims, and a model
# that answers `unclear` there fails a correct implementation. `stable` is among them and
# not among the code checks: the two runs it compares each make their OWN stage-3 call on
# the same pair, so a model that answers `same` one way and `unclear` the other fails an
# implementation that is perfectly order-stable. Order stability is enforced where it can
# be decided — `test_merge.py` above asserts it under each of the three stubbed decisions,
# which is also where `count`, `same-claim` and `same-evidence` are decided, and that arm
# may never be skipped. These four are reported here, not enforced.
# `cjk-skipped` belongs with the CODE group and not with these: G12's skip is selected by
# the row id or the codepoint share, so it is decided without asking the model anything,
# and the whole point of the marker is that a cluster reaches this list having made no jev
# call at all. A check computed and then left out of both tuples enforces nothing, which
# is what an earlier draft did to it.
CODE = ('pointer-folds', 'pointer-folds-both', 'unmerged', 'logged', 'cjk-skipped',
        'independent-negative')
# independent-negative is CODE and not JUDGED: stages 1 and 2 fold on a url relation, so
# `independent: false` there is decided by the code and not by a model answer. Left out of
# both tuples it was computed and discarded, and a blanket `independent: true`
# implementation still printed MERGE-OK -- the exact hole this pair of checks closes.
JUDGED = ('count', 'same-claim', 'same-evidence', 'independent', 'stable')
bad_code = [k for k in CODE if not checks[k]]
bad_judged = [k for k in JUDGED if not checks[k]]
if bad_code:
    print('MERGE-FAIL ' + ','.join(bad_code))
elif bad_judged:
    # not a failure of this phase: the live model did not call the fixture pair the same.
    # Phase 8 measures the merge on a real run; this line says the judgement went the
    # other way on one pair, and the stubbed test has already proved the wiring.
    print('MERGE-OK')
    print('MERGE-LIVE-UNCERTAIN ' + ','.join(bad_judged), file=sys.stderr)
else:
    print('MERGE-OK')
PY
