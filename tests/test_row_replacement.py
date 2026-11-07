"""Owner-approved guarantees in docs/specs/row-replacement.md.

All queue writes and commits use private repositories; external lane startup and
controller wakeups are replaced so these guards never start workers.
"""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT))
import todo_v3 as V
from harness.farm import controller as C
from harness.farm import spec as F

OLD, NEW, OTHER, DEP, STEP, PARENT = [f't-ah-20261101-00000{i}' for i in range(6)]
WORDS = '4 この行を置き換える。\n  exact spacing stays.  '


def spec(extra=''):
    return ('# Probe\n\n## Scope\n\n`check.py` checks the result.\n\n'
            '## Owned paths\n\n- `check.py`\n\n## Acceptance\n\n'
            '`python3 check.py`\n\n' + extra)


def replacement(target=OLD, words=WORDS):
    return f'## Replaces\n\n`{target}`\n\n{words}\n\n'


def run_git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def commit(root):
    run_git(root, 'add', '-A')
    run_git(root, 'commit', '-q', '--allow-empty', '-m', 'Fixture checkpoint')
    return run_git(root, 'rev-parse', 'HEAD')


def rows(root):
    return V.rows_from((root / V.QUEUE).read_text())


def row(root, identity):
    return next(r for r in rows(root) if r['id'] == identity)


def path(identity):
    return f'docs/specs/{identity}.md'


def save(root, records):
    (root / V.QUEUE).write_text(V.dump_rows(records))


def edit_row(root, identity, **changes):
    records = rows(root)
    next(r for r in records if r['id'] == identity).update(changes)
    save(root, records)


def add(root, identity, extra='', **changes):
    (root / path(identity)).write_text(spec(extra))
    records = rows(root)
    item = V.new_row(identity, path(identity))
    item.update(changes)
    save(root, [*records, item])


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    root.mkdir()
    run_git(root, 'init', '-q', '-b', 'main')
    run_git(root, 'config', 'user.name', 'Replacement guard')
    run_git(root, 'config', 'user.email', 'guard@example.invalid')
    run_git(root, 'config', 'core.hooksPath', '/dev/null')
    (root / 'docs/specs').mkdir(parents=True)
    (root / V.QUEUE).write_text('')
    (root / 'check.py').write_text('pass\n')
    for identity in (OLD, NEW, OTHER):
        add(root, identity, replacement() if identity == NEW else '')
    commit(root)
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    monkeypatch.setattr(C, 'detach', lambda *a, **k: None)
    monkeypatch.setattr(C.Controller, 'start_check', lambda *a: None)
    monkeypatch.setattr(C.Controller, 'starting', lambda self, lane, state:
                        self.save(lane, dict(state, state='closed')))
    return root


def ready(root):
    return {r['id'] for r in V.ready_rows(root)}


def reconcile(root, identity=NEW, outcome='DONE', **kwargs):
    return V.reconcile(root, identity, outcome, run_git(root, 'rev-parse', 'HEAD'),
                       note='Observed completion', **kwargs)


def questions(root):
    return [i for i in V.input_records(root)
            if i.get('recipient') == 'owner' and i.get('type') == 'ESCALATION']


def pass_once(root):
    C.Controller(root).pass_once()


def transfer(root, outcome):
    if outcome == 'REMAINDER':
        survivor_path = 'docs/specs/remainder.md'
        (root / survivor_path).write_text(spec(
            f'Origin {path(NEW)} {run_git(root, "rev-parse", "HEAD")}\n'))
        result = reconcile(root, outcome=outcome, remainder_path=survivor_path)
        return result['reason'].split('remainder ')[1].split()[0]
    reconcile(root, outcome=outcome, target=OTHER)
    return OTHER


def test_failed_replacement_question_still_drives_lanes(repo, monkeypatch):
    # Recording a question runs last, so its failure cannot stop lane handling.
    V.drop(repo, NEW, 'Stop')
    driven = []
    monkeypatch.setattr(C, 'detach', lambda root, kind, lane: driven.append(lane))
    monkeypatch.setattr(C.Controller, 'registry', lambda self: [])
    monkeypatch.setattr(C.Controller, 'files', lambda self: [('190743-9', dict(state='running', row=OTHER))])
    monkeypatch.setattr(C.Controller, 'actionable', lambda self, state: True)
    monkeypatch.setattr(C.Controller, 'idle', lambda self, lane: True)

    def broken(self, *a, **k):
        raise RuntimeError('commit failed')
    monkeypatch.setattr(C.Controller, 'escalate', broken)
    with pytest.raises(RuntimeError):
        pass_once(repo)
    assert driven == ['190743-9']
