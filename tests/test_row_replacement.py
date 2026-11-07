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


def test_validate_rejects_malformed_replacements(repo):
    for body in ('`bad-id`\nwords', f'`{OLD}`', f'`{OLD}` extra\nwords',
                 '`t-ah-20261101-000059`\nwords', f'`{NEW}`\nwords'):
        (repo / path(NEW)).write_text(spec('## Replaces\n\n' + body + '\n'))
        with pytest.raises(V.V3Error):
            V.load(repo)
    (repo / path(NEW)).write_text(spec(replacement()))
    edit_row(repo, OLD, status='dropped', reason='Previously replaced')
    V.load(repo)  # terminal targets remain valid


def test_admit_refuses_terminal_and_lane_held_targets(repo, monkeypatch):
    candidate = 'docs/specs/candidate.md'
    (repo / candidate).write_text(spec(replacement()))
    # Admission needs an existing decision namespace; use an unchanged record
    # so a missing ledger cannot masquerade as a replacement refusal.
    unit = 'docs/decisions/units/d-ah-20261028-172119.md'
    (repo / unit).parent.mkdir(parents=True)
    (repo / unit).write_bytes((ROOT / unit).read_bytes())
    monkeypatch.setattr(V, 'derived_owned_paths', lambda *a: ['check.py'])
    for status, reason, lanes in [
            ('done', 'Done', []), ('dropped', 'Dropped', []),
            ('open', '', [dict(row_id=OLD, contract={'owned_paths': []})]),
            ('open', '', [dict(row_id=PARENT, contract={'owned_paths': [path(OLD)]})])]:
        if lanes and lanes[0]['row_id'] == PARENT:
            add(repo, PARENT)
            (repo / path(OLD)).write_text(spec(f'## Next step of\n\n`{PARENT}`\n'))
            edit_row(repo, OLD, depends_on=[PARENT])
        edit_row(repo, OLD, status=status, reason=reason)
        commit(repo)
        monkeypatch.setattr(V, 'active_contracts', lambda root: lanes)
        before = (repo / V.QUEUE).read_bytes()
        with pytest.raises(V.V3Error, match='replaced row'):
            V.admit(repo, candidate, owner_words='Adopt', why='Probe', hold=True)
        assert (repo / V.QUEUE).read_bytes() == before


def test_ready_and_plan_withhold_replaced_rows(repo):
    for status, reason in [('open', ''), ('waiting_owner', 'LANDING: wait'), ('blocked', 'No resource')]:
        edit_row(repo, NEW, status=status, reason=reason)
        assert OLD not in ready(repo)
        plan = C.Controller(repo).plan(repo)
        assert OLD not in {i['row'] for i in [*plan['start'], *plan['escalate']]}
    (repo / path(NEW)).write_text(spec())
    assert OLD in ready(repo)


def test_continue_keeps_old_row_and_withholds_it(repo):
    before = row(repo, OLD)
    reconcile(repo, outcome='CONTINUE')
    assert row(repo, OLD) == before
    assert OLD not in ready(repo)


@pytest.mark.parametrize('status,reason', [('open', ''), ('waiting_owner', 'LANDING: wait'),
                                         ('blocked', 'Unavailable')])
def test_done_closes_old_with_exact_words_and_commit(repo, status, reason):
    edit_row(repo, OLD, status=status, reason=reason, hold=True, session='original-session')
    commit(repo)
    before = row(repo, OLD)
    revision = run_git(repo, 'rev-parse', 'HEAD')
    reconcile(repo)
    assert row(repo, OLD) == dict(before, status='dropped', reason=(
        f'Replaced by {NEW} ({path(NEW)}), done in {revision}: {WORDS}'))


def test_done_of_parent_carries_replacement(repo):
    add(repo, PARENT)
    (repo / path(NEW)).write_text(spec(replacement() + f'## Next step of\n\n`{PARENT}`\n'))
    edit_row(repo, NEW, depends_on=[PARENT])
    revision = commit(repo)
    reconcile(repo, PARENT)
    assert row(repo, NEW)['status'] == 'done'
    assert row(repo, OLD)['reason'] == f'Replaced by {NEW} ({path(NEW)}), done in {revision}: {WORDS}'


def transfer(root, outcome):
    if outcome == 'REMAINDER':
        survivor_path = 'docs/specs/remainder.md'
        (root / survivor_path).write_text(spec(
            f'Origin {path(NEW)} {run_git(root, "rev-parse", "HEAD")}\n'))
        result = reconcile(root, outcome=outcome, remainder_path=survivor_path)
        return result['reason'].split('remainder ')[1].split()[0]
    reconcile(root, outcome=outcome, target=OTHER)
    return OTHER


def test_remainder_and_consolidate_pass_replacement_to_survivor(repo):
    # Two hops exercise repeated traversal, not just a single successor.
    before = row(repo, OLD)
    survivor = transfer(repo, 'REMAINDER')
    assert row(repo, OLD) == before and OLD not in ready(repo)
    pass_once(repo)
    assert not questions(repo)
    V.reconcile(repo, survivor, 'CONSOLIDATE', run_git(repo, 'rev-parse', 'HEAD'),
                note='Combine', target=OTHER)
    assert row(repo, OLD) == before and OLD not in ready(repo)
    pass_once(repo)
    assert not questions(repo)
    revision = commit(repo)
    reconcile(repo, OTHER)
    assert row(repo, OLD)['reason'] == (
        f'Replaced by {OTHER} ({path(OTHER)}), done in {revision}, taking over from {NEW}: {WORDS}')


def test_consolidate_into_another_row_waits_until_done(repo):
    before = row(repo, OLD)
    transfer(repo, 'CONSOLIDATE')
    assert row(repo, OLD) == before and OLD not in ready(repo)
    pass_once(repo)
    assert not questions(repo)
    revision = commit(repo)
    reconcile(repo, OTHER)
    assert row(repo, OLD)['reason'] == (
        f'Replaced by {OTHER} ({path(OTHER)}), done in {revision}, taking over from {NEW}: {WORDS}')


def test_consolidate_back_to_old_restores_it_without_question(repo):
    assert OLD not in ready(repo)
    reconcile(repo, outcome='CONSOLIDATE', target=OLD)
    assert row(repo, OLD)['status'] == 'open' and OLD in ready(repo)
    pass_once(repo)
    assert not questions(repo)


def test_already_done_replacement_closes_on_unrelated_reconciliation(repo):
    first = run_git(repo, 'rev-parse', 'HEAD')
    edit_row(repo, NEW, status='done', reason=f'Reconciliation {first} {NEW} DONE: Earlier work')
    commit(repo)
    reconcile(repo, OTHER)
    assert row(repo, OLD)['reason'] == f'Replaced by {NEW} ({path(NEW)}), done in {first}: {WORDS}'


def test_dependants_and_next_steps_move_atomically(repo, monkeypatch):
    add(repo, DEP, depends_on=[OLD, NEW])
    add(repo, STEP, f'## Next step of\n\n`{OLD}`\n', depends_on=[OLD])
    commit(repo)
    before = {p.relative_to(repo): p.read_bytes() for p in (repo / 'docs').rglob('*') if p.is_file()}
    real_publish = V.publish
    def fail(root, queue, original, records, *a, **k):
        real_publish(root, queue, original, records, *a, **k)
        raise RuntimeError('Injected queue publication failure')
    monkeypatch.setattr(V, 'publish', fail)
    with pytest.raises(RuntimeError, match='Injected'):
        reconcile(repo)
    assert before == {p.relative_to(repo): p.read_bytes() for p in (repo / 'docs').rglob('*') if p.is_file()}
    monkeypatch.setattr(V, 'publish', real_publish)
    revision = run_git(repo, 'rev-parse', 'HEAD')
    F.finish(repo, SimpleNamespace(row_id=NEW, spec=path(NEW)), None, revision,
             SimpleNamespace(outcome='DONE', note='Observed completion', target=None, remainder_spec=None))
    assert row(repo, OLD)['status'] == 'dropped'
    assert row(repo, DEP)['depends_on'] == [NEW]
    assert row(repo, STEP)['depends_on'] == [NEW]
    text = (repo / path(STEP)).read_text()
    assert 'Next step of' not in V.sections(text)
    note = V.sections(text)['Execution notes']
    assert OLD in note and NEW in note and 'next step' in note.lower()
    assert run_git(repo, 'show', f'HEAD:{path(STEP)}') == text.strip()
    assert not run_git(repo, 'status', '--porcelain')


def test_terminal_replaced_rows_are_unchanged(repo):
    for status in ('done', 'dropped'):
        edit_row(repo, OLD, status=status, reason='Terminal history')
        before = row(repo, OLD)
        # A second active target proves the replacement sweep actually ran.
        (repo / path(OTHER)).write_text(spec(replacement(DEP)))
        if not any(r['id'] == DEP for r in rows(repo)):
            add(repo, DEP)
        edit_row(repo, NEW, status='open', reason='')
        edit_row(repo, OTHER, status='done', reason=f'Reconciliation {run_git(repo, "rev-parse", "HEAD")} {OTHER} DONE: Complete')
        edit_row(repo, DEP, status='open', reason='')
        commit(repo)
        reconcile(repo)
        assert row(repo, OLD) == before
        assert row(repo, DEP)['status'] == 'dropped'


def test_dropped_replacement_asks_once_despite_changed_spec(repo):
    V.drop(repo, NEW, 'Stop replacement')
    assert OLD not in ready(repo)
    pass_once(repo)
    first = questions(repo)
    assert len(first) == 1
    item = first[0]
    assert item['rows'] == [OLD] and not item['lane']
    assert item['evidence']['replacing_row'] == NEW
    assert item['evidence']['spec'] == path(NEW)
    assert item['evidence']['dropped_reason'] == row(repo, NEW)['reason']
    assert item['evidence']['owner_words'] == WORDS
    (repo / path(OLD)).write_text(spec('An unrelated Spec edit.\n'))
    commit(repo)
    pass_once(repo)
    pass_once(repo)
    assert questions(repo) == first


@pytest.mark.parametrize('handoff', [False, True])
def test_drop_after_continue_still_asks_and_names_original_after_transfer(repo, handoff):
    reconcile(repo, outcome='CONTINUE')
    commit(repo)
    survivor = transfer(repo, 'REMAINDER') if handoff else NEW
    commit(repo)
    V.drop(repo, survivor, 'Stop after partial work')
    pass_once(repo)
    item, = questions(repo)
    evidence = str(item['evidence'])
    assert survivor in evidence and NEW in evidence
    assert row(repo, survivor)['spec'] in evidence


def test_controller_applies_drop_answer(repo):
    V.drop(repo, NEW, 'Stop')
    pass_once(repo)
    item, = questions(repo)
    C.Controller(repo).answer(item['id'], '  drop  ', owner=True)
    pass_once(repo)
    assert row(repo, OLD)['status'] == 'dropped'
    assert row(repo, OLD)['reason'] == 'Owner approved dropping this row:   drop  '
    pass_once(repo)
    assert len(questions(repo)) == 1


@pytest.mark.parametrize('second_answer', ['Still something else', '  戻す\n', ' drop '])
def test_controller_restores_on_answer_and_limits_invalid_answers(repo, second_answer):
    V.drop(repo, NEW, 'Stop')
    pass_once(repo)
    first, = questions(repo)
    original = rows(repo)
    C.Controller(repo).answer(first['id'], 'Something else', owner=True)
    pass_once(repo)
    assert rows(repo) == original and OLD not in ready(repo)
    first, second = questions(repo)
    assert first['id'] in str(second['evidence']) and first['answer'] in str(second['evidence'])
    pass_once(repo)
    assert len(questions(repo)) == 2
    C.Controller(repo).answer(second['id'], second_answer, owner=True)
    pass_once(repo)
    if second_answer.strip() == 'drop':
        assert row(repo, OLD)['status'] == 'dropped'
        assert row(repo, OLD)['reason'] == f'Owner approved dropping this row: {second_answer}'
    else:
        assert rows(repo) == original and OLD in ready(repo)
    pass_once(repo)
    assert len(questions(repo)) == 2


def test_restore_answer_returns_old_to_ready(repo):
    V.drop(repo, NEW, 'Stop')
    pass_once(repo)
    item, = questions(repo)
    before = rows(repo)
    C.Controller(repo).answer(item['id'], '\n戻す  ', owner=True)
    pass_once(repo)
    assert rows(repo) == before and OLD in ready(repo)
    pass_once(repo)
    assert len(questions(repo)) == 1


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
