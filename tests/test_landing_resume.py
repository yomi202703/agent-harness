"""An answered landing-preparation stop prepares the landing again (f-ah-20261107-203132)."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT))
from harness.farm import controller as C

FAILURE = dict(code='landing-preparation', message='Controller landing preparation failed (exit 124): acceptance exceeded 600s')


def driver_with_done_round(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    (root / 'docs').mkdir(parents=True)
    rounds = tmp_path / 'rounds'
    rounds.mkdir()
    (rounds / 'round-1.json').write_text(json.dumps(dict(round=1, stage='complete', exit_code=0, verdict='ok',
                                                         judged_commit='0' * 40)))
    driver = C.Controller(root)
    monkeypatch.setattr(driver, 'registry', lambda: [dict(lane='guard-1', worktree=str(root), base_commit='0' * 40)])
    monkeypatch.setattr(C, 'detach', lambda *args: None)
    state = dict(state='running', row='guard-task', round_dir=str(rounds), offset=0, continued=False, flags=[])
    return driver, state


def answered(item):
    return dict(item, status='answered')


def test_an_answered_landing_preparation_stop_prepares_the_landing_again(tmp_path, monkeypatch):
    driver, state = driver_with_done_round(tmp_path, monkeypatch)
    item = dict(id='guard-input', type='ESCALATION', recipient='session', lane='guard-1', status='pending',
                rows=['guard-task'], evidence=dict(exit_code=124, stop_state=None, refusal=FAILURE))
    monkeypatch.setattr(driver, 'escalate', lambda *args: item)
    driver.waiting('guard-1', state, 124, None, None, dict(FAILURE))
    assert state['state'] == 'waiting' and state['resume_kind'] == 'landing'

    (driver.root / C.V.INPUTS).write_text(json.dumps(answered(item)) + '\n')
    assert driver.actionable(state)
    prepared = []
    monkeypatch.setattr(driver, 'landing', lambda lane, state, record, entry: prepared.append(record['round']))
    driver.drive_loop('guard-1', state)
    assert prepared == [1]


def test_a_landing_preparation_stop_saved_without_a_kind_also_resumes(tmp_path, monkeypatch):
    driver, state = driver_with_done_round(tmp_path, monkeypatch)
    item = dict(id='guard-input', type='ESCALATION', recipient='session', lane='guard-1', status='answered',
                rows=['guard-task'], evidence=dict(exit_code=124, stop_state=None, refusal=FAILURE))
    (driver.root / C.V.INPUTS).write_text(json.dumps(item) + '\n')
    state.update(state='waiting', input=item['id'], resume_kind=None)
    assert driver.resume_kind(state, item) == 'landing'
    assert driver.actionable(state)
    prepared = []
    monkeypatch.setattr(driver, 'landing', lambda lane, state, record, entry: prepared.append(record['round']))
    driver.drive_loop('guard-1', state)
    assert prepared == [1]
