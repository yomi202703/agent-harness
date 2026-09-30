"""Stub every active `bind: jev` row in the source table.

The alternative named in Phase 7's "When it does not work" for the condition that the
`bind: jev` rows must ship before `jevworker.py` imports. It is a file rather than a block
inside the plan for the 200-line phase cap, and a script rather than a documented recipe
because the date is a JSON **value**: `$(date +%F)` written into the file would be stored as
those nine characters.

Every active jev row and not a chosen one -- under this condition no jev row can run, so the
rows are selected by their fields. The `partner` jev rows are left exactly as they are
(`wiring.md` section "Stubbing the jev rows, and why the partners are left alone").

    python3 _dev/plan/exsource-jev/checks/stub-jev-rows.py

Prints `STUBBED <ids>`, or dies `no active bind:jev row to stub`.
"""
import datetime, json, os, pathlib

# The tree under test is the one this file lives in (<repo>/_dev/plan/exsource-jev/checks/<this>), never the
# installed skill: $HOME/.claude/skills symlinks into the main tree, so a $HOME
# default makes a lane run validate a tree nobody changed (d-ah-20260930-210728).
EX = pathlib.Path(os.environ.get(
    'EXSOURCE_HOME',
    str(pathlib.Path(__file__).resolve().parents[4] / 'skills/exsource')))
p = EX / 'reference/sources.json'
src = json.loads(p.read_text())
hit = [r for r in src if r.get('bind') == 'jev' and r.get('status') == 'active']
if not hit:
    raise SystemExit('no active bind:jev row to stub')
for r in hit:
    r['status'] = 'stub'
    r['skip-reason'] = 'jevworker-not-ready (%s)' % datetime.date.today().isoformat()
p.write_text(json.dumps(src, ensure_ascii=False, indent=2) + '\n')
print('STUBBED', ' '.join(r['id'] for r in hit))
