"""The running Supervisor removes a repository that is no longer on disk (docs/specs/test-leftover.md
Scope 5; f-ah-20261211-033501)."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_host_fixtures import ROOT, S, serving
from harness.supervisor import store

FAULT = lambda repository: json.dumps([repository, 'queue'])


def test_what_is_held_of_a_repository_is_its_own_and_no_other():
    queues = {'/gone': {}, '/gone-too': {}}
    faults = {FAULT('/gone'): {}, FAULT('/gone-too'): {}, json.dumps(['/gone', 'inbox']): {}}
    steps = [(1, dict(repository='/gone')), (2, dict(repository='/gone-too')), (3, dict())]
    requests = [(4, dict(repository='/gone')), (5, dict(kind='submit', message=dict(repository='/gone'))),
                (6, dict(repository='/gone/inner')), (7, dict(kind='submit', message={}))]
    assert S.holdings_of('/gone', queues, faults, steps, requests) == dict(
        queue=True, fault=FAULT('/gone'), steps=[1], requests=[4, 5])
    assert not any(S.holdings_of('/other', queues, faults, steps, requests).values())


def test_the_engine_removes_the_queue_fault_steps_requests_and_files_of_a_vanished_repository_alone(tmp_path):
    state, gone, kept = tmp_path / 'state', (tmp_path / 'gone').resolve(), (tmp_path / 'kept').resolve()
    kept.mkdir()
    engine = S.Supervisor(state, processes=dict)
    try:
        engine.s.setdefault('queues', {}).update({str(gone): {}, str(kept): {}})
        engine.queue_seen[str(gone)], engine.queue_closed[str(gone)] = set(), {}
        engine.install_queues.add(str(gone))
        for repository in (gone, kept):
            engine.fault(str(repository), 'queue', 'unreadable')
        keys = {}
        for name, repository in (('gone', gone), ('kept', kept)):
            keys[name] = (engine.registry.store.add('steps', dict(repository=str(repository))),
                          engine.registry.store.add('requests', dict(repository=str(repository))))
            for suffix in ('', '.err') if name == 'kept' else ('',):
                (state / f'step-{keys[name][0]}{suffix}').write_text('said')

        with pytest.raises(ValueError, match='still on disk'):
            engine.handle(dict(op='forget_repository', repository=str(kept)))
        with pytest.raises(ValueError, match='holds no queue'):
            engine.handle(dict(op='forget_repository', repository=str(tmp_path / 'unknown')))
        removed = engine.handle(dict(op='forget_repository', repository=str(gone)))

        assert removed == dict(repository=str(gone), queue=True, fault=True, steps=[keys['gone'][0]],
                               requests=[keys['gone'][1]])
        engine.registry.close()
        engine.registry = S.Registry(state)
        stored = engine.registry.state
        assert list(stored['queues']) == [str(kept)]
        assert list(stored['faults']) == [FAULT(str(kept))]
        for table, index in (('steps', 0), ('requests', 1)):
            assert [key for key, _ in engine.registry.store.all(table)] == [keys['kept'][index]], table
        assert str(gone) not in engine.queue_seen and str(gone) not in engine.queue_closed
        assert str(gone) not in engine.install_queues
        assert sorted(p.name for p in state.glob('step-*')) == \
            [f'step-{keys["kept"][0]}', f'step-{keys["kept"][0]}.err']
    finally:
        engine.close()


def command(state, *repositories):
    argv = [sys.executable, str(ROOT / 'harness/supervisor/supervisor.py'), '--state-dir', str(state), 'forget']
    for repository in repositories:
        argv += ['--repository', str(repository)]
    return subprocess.run(argv, capture_output=True, text=True, timeout=60)


def test_the_running_supervisor_forgets_a_vanished_repository_and_refuses_one_on_disk(tmp_path):
    with serving(tmp_path) as serve:
        gone, kept = tmp_path / 'gone', tmp_path / 'kept'
        for repository in (gone, kept):
            (repository / 'docs/rows').mkdir(parents=True)
            serve.call('watch', repository=str(repository))
        gone, kept = gone.resolve(), kept.resolve()
        shutil.rmtree(gone)
        registry = store.Store(serve.directory)
        try:
            keys = {}
            for name, repository in (('gone', gone), ('kept', kept)):
                entry = dict(name='adopt-worktree', argv=['true'], repository=str(repository), status='escalated',
                             request=None, turns=[], ctx={}, lane=None, row=None)
                keys[name] = (registry.add('steps', entry),
                              registry.add('requests', dict(kind='adopt', repository=str(repository), taken=True,
                                                            row='row')))
                for suffix in ('', '.err'):
                    (serve.directory / f'step-{keys[name][0]}{suffix}').write_text('said')
        finally:
            registry.close()

        done = command(serve.directory, gone, kept, tmp_path / 'unknown')

        assert done.returncode == 1, done.stdout + done.stderr
        assert f'{gone}: removed queue yes' in done.stdout
        assert f'{kept} is still on disk' in done.stderr and 'holds no queue' in done.stderr
        queues = serve.call('audit')['state']['queues']
        assert str(gone) not in queues and str(kept) in queues
        assert FAULT(str(gone)) not in serve.call('audit')['state']['faults']
        registry = store.Store(serve.directory)
        try:
            for table, index in (('steps', 0), ('requests', 1)):
                held = [key for key, _ in registry.all(table)]
                assert keys['gone'][index] not in held and keys['kept'][index] in held, table
        finally:
            registry.close()
        assert sorted(p.name for p in serve.directory.glob('step-*')) == \
            [f'step-{keys["kept"][0]}', f'step-{keys["kept"][0]}.err']
        assert serve.process.poll() is None
