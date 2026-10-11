"""Spec mechanism evidence: real controller/git/queue, independent fake agents."""
import base64
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
from types import SimpleNamespace

import pytest

from grill_harness import ROW, UNIT, SCRIPTS, row, seat_checkpoint, work
from process_scope import RunError
from spec_contract import Contract, lint_bytes, sha256, spec_reference
from validate_spec import QUESTIONS, check_report, validate
from round_adapter import load_tool


def sample():
    return json.loads((SCRIPTS.parent / 'specs/sample.json').read_text())


def fixture_spec():
    spec = sample()
    spec['scope'] = dict(paths=['code.txt', 'new/'], existing=['code.txt'], new=['new/result.py'])
    return spec


def admit(case, data=None, reference=None):
    data = json.dumps(fixture_spec()).encode() if data is None else data
    (case.repo / 'spec.json').write_bytes(data)
    ref = reference or dict(path='spec.json', sha256=sha256(data))
    unit = case.repo / 'docs/decisions/units' / (UNIT + '.md')
    unit.write_text('# Unit\n- choice: CONFLICTING-UNIT-OBLIGATION must build forbidden.txt\n- spec_ref: ' + json.dumps(ref) + '\n')
    case.git('add', '.')
    case.git('commit', '-m', 'Admit fixture spec')
    return ref, data


def test_valid_spec_and_documented_linter(tmp_path):
    data = json.dumps(sample()).encode()
    assert lint_bytes(data, SCRIPTS.parents[2])['schema_version'] == 1
    proc = subprocess.run([sys.executable, str(SCRIPTS / 'lint_spec.py'),
        str(SCRIPTS.parent / 'specs/sample.json'), '--repo', str(SCRIPTS.parents[2])], capture_output=True, text=True)
    assert proc.returncode == 0 and 'SPEC-OK sha256=' in proc.stdout


@pytest.fixture
def checkout(tmp_path):
    """lint_bytes reads only the checkout's files: code.txt exists, new/ does not."""
    (tmp_path / 'code.txt').write_text('base')
    return tmp_path


@pytest.mark.parametrize('defect,match', [
    ('duplicate', 'duplicate'), ('dangling', 'dangling'), ('uncovered', 'uncovered'),
    ('condition', 'empty text'), ('missing-existing', 'missing declared-existing'),
    ('new-outside', 'outside scope'), ('version', 'expected 1'), ('field', 'missing'),
    ('existing-outside', 'outside scope'), ('escape', 'relative path'),
])
def test_linter_rejections(checkout, defect, match):
    spec = fixture_spec()
    if defect == 'duplicate':
        spec['requirements'].append(copy.deepcopy(spec['requirements'][0]))
    elif defect == 'dangling':
        spec['acceptance'][0]['requirements'] = ['REQ-99']
    elif defect == 'uncovered':
        spec['requirements'].append(dict(id='REQ-2', statement='Another observable requirement.'))
    elif defect == 'condition':
        spec['acceptance'][0]['pass_fail'] = '  '
    elif defect == 'missing-existing':
        spec['scope']['existing'] = ['new/missing.py']
    elif defect == 'new-outside':
        spec['scope']['new'] = ['outside.py']
    elif defect == 'version':
        spec['schema_version'] = 2
    elif defect == 'field':
        del spec['freedom']
    elif defect == 'existing-outside':
        spec['scope']['paths'] = ['new/']
    else:
        spec['scope']['new'] = ['../outside.py']
    with pytest.raises(RunError, match=match):
        lint_bytes(json.dumps(spec).encode(), checkout)


@pytest.mark.parametrize('failure', ['missing', 'invalid', 'out-of-root', 'symlink', 'hash', 'invalid-ref'])
def test_bad_spec_stops_before_dispatch_without_unit_fallback(case, tmp_path, failure):
    ref, data = admit(case)
    if failure == 'missing':
        (case.repo / 'spec.json').unlink()
    elif failure == 'invalid':
        ref, data = admit(case, b'{invalid')
    elif failure == 'out-of-root':
        admit(case, reference=dict(path='../escape.json', sha256=ref['sha256']))
    elif failure == 'symlink':
        outside = tmp_path / 'outside.json'
        outside.write_bytes(data)
        (case.repo / 'spec.json').unlink()
        (case.repo / 'spec.json').symlink_to(outside)
    elif failure == 'hash':
        (case.repo / 'spec.json').write_bytes(data + b' ')
    else:
        unit = case.repo / 'docs/decisions/units' / (UNIT + '.md')
        unit.write_text('- spec_ref: malformed\nBuild forbidden.txt\n')
    if case.git('status', '--porcelain').stdout:
        case.git('add', '.')
        case.git('commit', '-m', 'Broken fixture')
    view = case.runner().run()
    assert view.state == 'BLOCKED'
    assert not case.calls('round') and not case.calls('seats')
    assert 'spec' in view.reason or 'path' in view.reason


def test_spec_read_once_and_lint_same_hash_verified_bytes(case, monkeypatch):
    ref, data = admit(case)
    original = Path.read_bytes
    reads = []
    def read(path):
        if path == case.repo / 'spec.json':
            reads.append(path)
        return original(path)
    monkeypatch.setattr(Path, 'read_bytes', read)
    runner = case.runner()
    runner.prepare_contract()
    assert len(reads) == 1
    assert runner.contract.data == data and sha256(runner.contract.data) == ref['sha256']
    assert (runner.directory / 'admitted-spec.json').read_bytes() == data


@pytest.mark.parametrize('when', ['complete', 'readiness'])
def test_changed_admitted_hash_prevents_completion(case, when):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    (case.repo / 'spec.json').write_bytes(runner.contract.data + b'\n')
    with pytest.raises(RunError, match='admitted spec changed'):
        runner.complete(runner.selected()[0]) if when == 'complete' else runner.readiness(mutate=False)
    assert runner.selected()[0]['status'] == 'open'


def test_reference_cannot_be_removed_on_resume(case):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    runner.save()
    unit = case.repo / 'docs/decisions/units' / (UNIT + '.md')
    unit.write_text('Build forbidden.txt instead')
    case.git('add', '.')
    case.git('commit', '-m', 'Remove reference')
    view = case.runner().run()
    assert view.state == 'BLOCKED' and 'spec_ref changed' in view.reason
    assert not case.calls('round')


@pytest.mark.parametrize('change', ['addition', 'rename', 'deletion'])
def test_final_changed_paths_reject_scope_violation(case, change):
    admit(case)
    if change == 'deletion':
        (case.repo / 'outside.txt').write_text('baseline')
        case.git('add', '.')
        case.git('commit', '-m', 'Outside baseline')
    runner = case.runner()
    runner.prepare_contract()
    if change == 'rename':
        case.git('mv', 'code.txt', 'outside.txt')
    elif change == 'addition':
        (case.repo / 'outside.txt').write_text('forbidden')
    else:
        (case.repo / 'outside.txt').unlink()
    case.git('add', '.')
    case.git('commit', '-m', 'Out of scope change')
    ready, reason = runner.readiness(mutate=False)
    assert not ready and 'outside spec scope: outside.txt' in reason


def test_legacy_unit_keeps_current_path(case):
    assert spec_reference(case.runner().unit_text()) is None
    runner = case.runner()
    assert runner.run().exit_code == 0
    assert runner.contract is None
    assert len(case.calls('round')) == 1
    assert 'BEGIN EXACT SPEC' not in case.calls('round')[0]['prompt']


@pytest.mark.parametrize('line_endings', ['LF', 'CRLF'])
def test_spec_writer_and_independent_reviewer_inputs(case, tmp_path, line_endings):
    data = json.dumps(fixture_spec(), indent=2).encode() + b'\n'
    if line_endings == 'CRLF':
        data = data.replace(b'\n', b'\r\n')
    ref, data = admit(case, data)
    actual = SCRIPTS.parents[1] / 'herdr-ops/scripts/round.py'
    tool = tmp_path / 'native-spec-backend.py'
    tool.write_text('import sys\nsys.path.insert(0, ' + repr(str(actual.parent)) + ')\n'
        + actual.read_text().replace('from __future__ import annotations\n', '') + '''
def call(script, *args):
    if script == 'deliver.py':
        task = Path(args[args.index('--task-file') + 1]).read_text()
        role = 'reviewer' if '--reviewer' in args else 'writer'
        directory = Path(args[args.index('--task-file') + 1]).parent
        brief = (C.compose_reviewer_brief(str(directory / 'review.md'), task, 'BASE', 'BRANCH')
                 if role == 'reviewer' else C.compose_brief(str(directory / 'writer.md'), task, True))
        code = "import os,sys,json; from pathlib import Path; Path(sys.argv[1]).write_text(json.dumps(dict(pid=os.getpid(),brief=sys.argv[2])))"
        subprocess.run([sys.executable, '-c', code, str(directory / (role + '-input.json')), brief], check=True)
    return {}
def run(args, previous, record, save, resume=False):
    directory = Path(record['paths']['directory'])
    task = directory / 'task.txt'
    task.write_text(task_text(args, previous, record))
    report = directory / 'writer.md'
    report.write_text('Verification evidence: greeting command produced Hello\\n with exit 0.')
    for role in ('writer', 'reviewer'):
        record[role].update(report=str(report), attempt_id='fake-' + role)
        call('deliver.py', '--' + role, '--task-file', task)
    record.update(stage='complete', stop_state=None, findings=[], verdict='ok', exit_code=0)
    save()
''')
    wrapper = tmp_path / 'entry.py'
    wrapper.write_text('import os, runpy, sys\nsys.path.insert(0, ' + repr(str(SCRIPTS))
        + ")\nos.environ['HERDR_ENV']='1'\nos.environ['GRILL_ROUND_TOOL']=" + repr(str(tool))
        + '\nrunpy.run_path(' + repr(str(SCRIPTS / 'round_adapter.py')) + ", run_name='__main__')\n")
    case.commands['round'] = [sys.executable, str(wrapper)]
    runner = case.runner()
    assert work(runner)['status'] == 'done'
    directory = Path(runner.round_progress(ROW)['attempts'][0]['directory']) / 'round-1'
    writer = json.loads((directory / 'writer-input.json').read_text())
    reviewer = json.loads((directory / 'reviewer-input.json').read_text())
    assert writer['pid'] != reviewer['pid']
    for captured in (writer, reviewer):
        brief = captured['brief']
        exact = base64.b64decode(brief.split('BEGIN EXACT SPEC BYTES (BASE64)\n')[1].split('\nEND EXACT SPEC BYTES')[0])
        assert exact == data and sha256(exact) == ref['sha256']
        assert 'CONFLICTING-UNIT-OBLIGATION' not in brief
        assert 'Build what the row and its unit state' not in brief
        assert 'sole source of task-specific build obligations' in brief
        assert str(runner.directory / 'admitted-spec.json') in brief
    review = reviewer['brief']
    assert 'assess independently every applicable ACC, all CONs and scope' in review
    assert 'writer assertion of success is not evidence' in review
    assert 'git diff BASE..BRANCH' in review
    assert 'Writer verification evidence' in review and str(directory / 'writer.md') in review


def validator_report(data):
    report = json.loads((SCRIPTS.parent / 'specs/validator-stub-report.json').read_text())
    report['sha256'] = sha256(data)
    return report


def test_validator_fresh_read_only_exact_draft_full_report(tmp_path):
    data = json.dumps(sample(), indent=2).encode() + b'\n'
    draft = tmp_path / 'draft.json'
    draft.write_bytes(data)
    captured = []
    report = validator_report(data)
    def run_exec(prompt, **options):
        captured.append((prompt, options))
        return SimpleNamespace(payload=report, thread_id='separate-validator-thread',
                               stdout='unfiltered events\n', stderr='unfiltered diagnostics\n')
    agent = SimpleNamespace(READ_ONLY_NETWORK='read-only-network', run_exec=run_exec)
    output = tmp_path / 'validation'
    result = validate(draft, SCRIPTS.parents[2], 'Owner words distinct from interpretation.', ['code.txt'],
        [dict(path='evidence.txt', text='Read-only evidence')], output, agent=agent)
    assert (output / 'draft.json').read_bytes() == data
    assert json.loads(result.read_text()) == report  # requests and unknowns survive without filtering
    prompt, options = captured[0]
    assert options['access'] == 'read-only-network' and 'resume' not in options
    assert options['cwd'] == SCRIPTS.parents[2]
    assert data.decode() in prompt and all(q in prompt for q in QUESTIONS)
    assert 'NO authority' in prompt and 'GitHub and arXiv' in prompt
    assert json.loads((output / 'invocation.json').read_text())['thread_id'] == 'separate-validator-thread'
    assert json.loads((output / 'invocation.json').read_text())['access'] == 'read-only-network'
    assert (output / 'events.jsonl').read_text() == 'unfiltered events\n'
    assert (output / 'stderr.txt').read_text() == 'unfiltered diagnostics\n'
    with pytest.raises(FileExistsError):
        validate(draft, SCRIPTS.parents[2], '', [], [], output, agent=agent)


def test_validator_real_client_invocation_has_only_investigation_access(tmp_path, monkeypatch):
    client = load_tool(SCRIPTS.parents[2] / 'skills/codex-ops/scripts/client.py',
                       'validator_capabilities_client')
    monkeypatch.setattr(client, 'check_version', lambda *a, **k: client.TESTED_VERSION)
    data = json.dumps(sample()).encode()
    draft = tmp_path / 'draft.json'
    draft.write_bytes(data)
    calls = []
    def runner(argv, **options):
        calls.append((argv, options))
        Path(argv[argv.index('-o') + 1]).write_text(json.dumps(validator_report(data)))
        return 0, ('{"type":"thread.started","thread_id":"fresh-validator"}\n'
                   '{"type":"turn.completed","usage":{}}\n'), ''
    monkeypatch.setattr(client, '_subprocess_runner', runner)
    validate(draft, SCRIPTS.parents[2], 'words', ['code.txt'], [], tmp_path / 'output', agent=client)
    assert len(calls) == 1
    argv, options = calls[0]
    config = {}
    for index, word in enumerate(argv[:-1]):
        if word == '-c':
            override = argv[index + 1]
            try:
                config.update(tomllib.loads(override))
            except tomllib.TOMLDecodeError:
                key, value = override.split('=', 1)  # CLI falls back to a string
                config[key] = value
    name = config['default_permissions']
    assert config['permissions'] == {name: {
        'filesystem': {':root': 'read', ':slash_tmp': 'read', ':tmpdir': 'read'},
        'network': {'enabled': True}}}
    assert config['web_search'] == 'live'
    assert config['agents']['enabled'] is False
    assert not {'--sandbox', '--add-dir', '-p', client.BYPASS_FLAG, 'resume'} & set(argv)
    assert 'sandbox_mode' not in config
    assert all(flag in argv for flag in ('plugins', 'apps', 'multi_agent', 'multi_agent_v2'))
    assert options['cwd'] == str(SCRIPTS.parents[2])


@pytest.mark.parametrize('bad', ['hash', 'question', 'evidence', 'requests'])
def test_validator_rejects_incomplete_report(bad):
    report = validator_report(b'bytes')
    if bad == 'hash':
        report['sha256'] = '0' * 64
    elif bad == 'question':
        del report['answers'][QUESTIONS[0]]
    elif bad == 'evidence':
        report['observations'][0]['evidence'] = []
    else:
        del report['requests']
    with pytest.raises(RunError):
        check_report(report, sha256(b'bytes'))


@pytest.mark.parametrize('category', ['new', 'existing'])
def test_scope_categories_are_enforced_inside_enclosing_paths(case, category):
    spec = fixture_spec()
    spec['scope']['paths'] = ['code.txt', 'new/']
    if category == 'existing':
        spec['scope']['existing'] = []
    admit(case, json.dumps(spec).encode())
    runner = case.runner()
    runner.prepare_contract()
    path = 'code.txt' if category == 'existing' else 'new/undeclared.py'
    target = case.repo / path
    target.parent.mkdir(exist_ok=True)
    target.write_text('lasting change')
    case.git('add', '.')
    case.git('commit', '-m', 'Undeclared scope category')
    with pytest.raises(RunError, match='not declared ' + category):
        runner.check_contract_completion()


def test_declared_new_and_existing_changes_pass_scope(case):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    (case.repo / 'code.txt').write_text('permitted existing change')
    (case.repo / 'new').mkdir()
    (case.repo / 'new/result.py').write_text('permitted new path')
    case.git('add', '.')
    case.git('commit', '-m', 'Within scope')
    runner.check_contract_completion()


def test_untracked_lasting_scope_violation_is_refused(case):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    (case.repo / 'outside.txt').write_text('uncommitted lasting change')
    with pytest.raises(RunError, match='outside spec scope'):
        runner.check_contract_completion()


def test_scope_failure_is_a_repair_round_not_an_owner_decision(case):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    (case.repo / 'outside.txt').write_text('repairable scope violation')
    case.git('add', '.')
    case.git('commit', '-m', 'Bad worker change')
    assert runner.complete(runner.selected()[0]) is False
    assert 'scope verification failed' in runner.state['acceptance_finding']
    assert runner.selected()[0]['status'] == 'open'
    ready, reason = runner.readiness(mutate=True)
    assert not ready
    added = next(r for r in runner.selected() if r.get('origin') == ROW)
    assert added['status'] == 'open' and added['origin'] == ROW
    assert 'Restore the admitted spec scope' in added['body']


def test_direct_resumed_work_row_cannot_bypass_spec_gate(case):
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    runner.save()
    (case.repo / 'spec.json').unlink()
    resumed = case.runner()
    with pytest.raises(RunError, match='missing/unreadable spec'):
        resumed.work_row(ROW)
    assert not case.calls('round')


def test_direct_completion_cannot_bypass_spec_gate(case):
    admit(case)
    (case.repo / 'spec.json').write_text('changed after admission')
    runner = case.runner()
    with pytest.raises(RunError, match='SHA-256 mismatch'):
        runner.complete(runner.selected()[0])
    assert runner.selected()[0]['status'] == 'open'


@pytest.mark.parametrize('source', ['round-prerequisite', 'naked-agent'])
def test_derivability_reviewer_uses_exact_spec_instead_of_conflicting_unit(case, tmp_path, source):
    ref, data = admit(case)
    captured = tmp_path / 'derivability-input.json'
    wrapper = tmp_path / 'derivability-agent.py'
    wrapper.write_text('''import json, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, ''' + repr(str(SCRIPTS)) + ''')
import external
def run_exec(prompt, **options):
    Path(''' + repr(str(captured)) + ''').write_text(json.dumps(dict(prompt=prompt, options=options)))
    return SimpleNamespace(payload=dict(derived=True, body='Implement the REQ-1 prerequisite',
        owned_paths=['code.txt'], question='', acceptance=None, same_theme_as=None))
external.load_tool = lambda *args: SimpleNamespace(READ_ONLY='read-only', run_exec=run_exec)
raise SystemExit(external.main(['derive', '--tools-root', ''' + repr(str(SCRIPTS.parents[2])) + ''']))
''')
    case.commands['derive'] = [sys.executable, str(wrapper)]
    runner = case.runner()
    finding = dict(claim='Implement the REQ-1 prerequisite', evidence='REQ-1 is not implemented',
        affected_scope=['code.txt'], proposed_action='Implement REQ-1 before the dependent repair')
    result = runner.derive_attempt(finding, source, origin=ROW if source == 'round-prerequisite' else None)
    assert result.derived
    invocation = json.loads(captured.read_text())
    prompt = invocation['prompt']
    # The JSON request contains the exact same contract used for work/review.
    request = json.loads(prompt.split('\n', 1)[1])
    contract = request['task_contract']
    exact = base64.b64decode(contract.split('BEGIN EXACT SPEC BYTES (BASE64)\n')[1].split('\nEND EXACT SPEC BYTES')[0])
    assert exact == data and sha256(exact) == ref['sha256']
    assert 'sole source of task-specific build obligations' in prompt
    assert 'CONFLICTING-UNIT-OBLIGATION' not in prompt
    assert 'Decide whether the admitted unit derives' not in prompt
    assert invocation['options']['access'] == 'read-only'
    assert 'resume' not in invocation['options']


def test_direct_derivability_review_cannot_bypass_spec_gate(case):
    admit(case)
    (case.repo / 'spec.json').unlink()
    with pytest.raises(RunError, match='missing/unreadable spec'):
        case.runner().derive_attempt({}, 'round-prerequisite', origin=ROW)
    assert not case.calls('derive')


@pytest.mark.parametrize('change', ['deletion', 'rename'])
@pytest.mark.parametrize('subtree', [False, True])
def test_resumed_spec_checks_existing_scope_at_admitted_base(case, change, subtree):
    spec = fixture_spec()
    old, new = ('old/code.txt', 'new/result.py') if subtree else ('code.txt', 'new/result.py')
    if subtree:
        (case.repo / 'old').mkdir()
        (case.repo / old).write_text('base')
        spec['scope'] = dict(paths=['old/', 'new/'], existing=['old/'], new=['new/'])
    admit(case, json.dumps(spec).encode())
    runner = case.runner()
    runner.prepare_contract()
    runner.save()
    base = runner.state['base']
    if change == 'deletion':
        (case.repo / old).unlink()
        if subtree:
            (case.repo / 'old').rmdir()
    else:
        (case.repo / 'new').mkdir()
        case.git('mv', 'old' if subtree else old, 'new/renamed' if subtree else new)
    case.git('add', '.')
    case.git('commit', '-m', 'Permitted scope change before resume')
    assert not (case.repo / old).exists()
    resumed = case.runner()
    assert resumed.state['base'] == base
    # The resumed round and completion check scope against the admitted base;
    # the generated seat passes then leave run() its readiness check.
    resumed.prepare_contract()
    assert work(resumed)['status'] == 'done'
    seat_checkpoint(case)
    resumed = case.runner()
    assert resumed.run().state == 'READY_TO_LAND'
    assert resumed.contract.data == runner.contract.data


def test_resume_rejects_existing_path_absent_at_admitted_base(case):
    spec = fixture_spec()
    spec['scope']['existing'].append('new/')
    admit(case, json.dumps(spec).encode())
    runner = case.runner()
    runner.save()  # Pin a base in which the declared directory does not exist.
    (case.repo / 'new').mkdir()
    (case.repo / 'new/result.py').write_text('added after base')
    case.git('add', '.')
    case.git('commit', '-m', 'Current tree cannot satisfy a false admission premise')
    view = case.runner().run()
    assert view.state == 'BLOCKED' and 'missing declared-existing path: new/' in view.reason
    assert not case.calls('round')
