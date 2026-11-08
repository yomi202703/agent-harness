"""Owner-approved round guarantees in docs/specs/investigate-one-role.md."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/investigate.py'

FAKE = r'''
import json, os, sys
from pathlib import Path
config = json.loads(Path(os.environ['FAKE_CONFIG']).read_text())
text = sys.stdin.read()
spec = Path('docs/specs/topic.md')
with Path(os.environ['FAKE_LOG']).open('a') as log:
    log.write(json.dumps({'argv': sys.argv[1:], 'stdin': text, 'cwd': os.getcwd(),
                          'initial': spec.read_bytes().decode('utf-8'),
                          'legacy': Path('_dev/owner-words/legacy.md').read_text()
                          if Path('_dev/owner-words/legacy.md').exists() else None}) + '\n')
mode = config.get('mode', 'valid')
spec.write_text(config.get('content', '# Spec\n'))
if mode == 'other':
    Path('other.md').write_text('unpermitted change')
if mode == 'empty':
    spec.write_text('')
if mode == 'symlink':
    spec.unlink()
    spec.symlink_to('../../README.md')
if mode == 'missing':
    spec.unlink()
if mode == 'nonzero':
    sys.exit(7)
if mode == 'race':
    Path(os.environ['REPOSITORY_SPEC']).write_text('external edit\n')
answer = {'answers': [{'question': n, 'claims': []} for n in range(1, 6)],
          'looked_at': ['README.md'], 'owner_questions': config.get('questions', [])}
if mode == 'invalid':
    answer['answers'] = []
print(json.dumps({'type': 'result', 'is_error': False, 'structured_output': answer}))
'''


class Investigation:
    def __init__(self, path):
        self.path = path
        self.repo = path / 'repo'
        self.repo.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'investigation test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'core.hooksPath', '/dev/null')
        (self.repo / '.gitignore').write_text('_dev/explore/\n')
        (self.repo / 'README.md').write_text('checked baseline\n')
        self.commit('baseline')
        self.bin = path / 'bin'
        self.bin.mkdir()
        fake = self.bin / 'claude'
        fake.write_text(f'#!{sys.executable}\n' + FAKE)
        fake.chmod(0o755)
        self.log = path / 'fake.jsonl'
        self.config = path / 'config.json'
        self.transcript = path / 'transcript.jsonl'
        self.observations = path / 'observations.json'
        self.observations.write_text('[{"path":"README.md","line":1,"text":"checked baseline"}]')
        self.env = {**os.environ, 'PATH': str(self.bin) + os.pathsep + os.environ['PATH'],
                    'FAKE_CONFIG': str(self.config), 'FAKE_LOG': str(self.log),
                    'REPOSITORY_SPEC': str(self.spec), 'PYTHONDONTWRITEBYTECODE': '1'}

    @property
    def directory(self):
        return self.repo / '_dev/explore/topic'

    @property
    def spec(self):
        return self.repo / 'docs/specs/topic.md'

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True).strip()

    def commit(self, message):
        self.git('add', '.')
        self.git('commit', '-qm', message)
        return self.git('rev-parse', 'HEAD')

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def status(self):
        return json.loads((self.directory / 'status.json').read_text())

    def invoke(self, mode='brief', words=None, recorded=None, config=None, extra=()):
        words = ['owner words'] if words is None else words
        recorded = words if recorded is None else recorded
        self.config.write_text(json.dumps(config or {}))
        self.transcript.write_text('\n'.join(json.dumps({
            'type': 'user', 'origin': {'kind': 'human'}, 'message': {'content':
                '<command-name>/investigate</command-name><command-args>' + word + '</command-args>'}
        }) for word in recorded))
        argv = [sys.executable, str(SCRIPT), mode, '--name', 'topic', '--transcript', str(self.transcript)]
        for word in words:
            argv += ['--owner-words', word]
        if mode == 'brief':
            argv += ['--observations', str(self.observations)]
        return subprocess.run([*argv, *extra], cwd=self.repo, env=self.env, text=True, capture_output=True)

    def finish(self, number):
        end = time.monotonic() + 15
        while time.monotonic() < end:
            status = self.status()
            if status['state'] != 'running':
                return status
            time.sleep(.02)
        pytest.fail(f'round {number} did not finish: {self.status()}')

    def start(self, number=1, **kwargs):
        result = self.invoke('brief' if number == 1 else 'answer', **kwargs)
        assert result.returncode == 0, result.stderr
        return self.finish(number)

    def files(self):
        return {str(p.relative_to(self.repo)): p.read_bytes()
                for p in self.repo.rglob('*') if p.is_file() and '.git' not in p.relative_to(self.repo).parts}


@pytest.fixture
def inv(tmp_path):
    return Investigation(tmp_path)


def test_round_one_investigates_and_publishes_with_one_role(inv):
    head = inv.git('rev-parse', 'HEAD')
    status = inv.start(words=['owner\nwords', 'second command'],
                       config={'content': '# First draft\n', 'questions': ['Which audience?']})
    assert status['state'] == 'completed'
    assert status['round'] == 1 and status['owner_questions'] == 1
    assert status['spec'] == 'docs/specs/topic.md'
    assert status['spec_sha256'] == hashlib.sha256(inv.spec.read_bytes()).hexdigest()
    assert inv.spec.read_text() == '# First draft\n'
    assert inv.git('rev-parse', status['commit'] + '^') == head
    assert inv.git('rev-parse', 'investigate/topic') == status['commit']
    assert inv.git('rev-parse', 'HEAD') == head
    assert inv.git('diff', '--cached') == ''
    calls = inv.calls()
    assert len(calls) == 1 and calls[0]['initial'] == ''
    argv = calls[0]['argv']
    assert argv[argv.index('--tools') + 1] == 'Read,Glob,WebSearch,WebFetch,Edit'
    assert argv[argv.index('--allowedTools') + 1:argv.index('--permission-mode')] == [
        'Read', 'Glob', 'WebSearch', 'WebFetch', 'Edit(docs/specs/topic.md)']
    assert argv[argv.index('--permission-mode') + 1] == 'dontAsk'
    assert '--no-session-persistence' in argv and '--json-schema' in argv
    assert str(ROOT / 'docs/specs/spec-writing.md') in calls[0]['stdin']
    assert not Path(calls[0]['cwd']).exists()
    assert set(p.name for p in (inv.directory / 'round-1').iterdir()) == {
        'brief.md', 'claude.json', 'report.md', 'runner.log'}


def test_later_rounds_keep_words_questions_draft_and_current_head(inv):
    inv.start(words=['first words\r\n\n'], config={'content': '# First\r\n', 'questions': ['First question?']})
    # A committed draft is absent from visible_files; it must still be carried.
    second_head = inv.commit('adopt draft in current HEAD')
    second = inv.start(2, words=['second words'],
                       config={'content': '# Second\n', 'questions': ['Second question?\nWith detail.']})
    assert second['state'] == 'completed'
    assert inv.git('rev-parse', second['commit'] + '^') == second_head
    assert inv.git('show', second['commit'] + ':docs/specs/topic.md') == '# First'
    third = inv.start(3, words=['third words'], config={'content': '# Third\n'})
    assert third['state'] == 'completed'
    calls = inv.calls()
    assert len(calls) == 3 and len({c['cwd'] for c in calls}) == 3
    assert all(c['argv'] == calls[0]['argv'] for c in calls)
    assert calls[1]['initial'] == '# First\r\n' and calls[2]['initial'] == '# Second\n'
    for n, call in enumerate(calls, 1):
        text = call['stdin']
        assert '# Owner\'s words (verbatim)\n\n## Round 1\n\nfirst words' in text
        if n >= 2:
            assert '## Round 2\n\nsecond words' in text
            assert '# Questions the investigators asked\n\n## Round 1\n\n1. First question?' in text
        if n == 3:
            assert '## Round 3\n\nthird words' in text
            assert '## Round 2\n\n1. Second question?\nWith detail.' in text
    owner_words = (inv.directory / 'owner-words.md').read_bytes().decode('utf-8')
    assert owner_words == ("# Owner's words (verbatim)\n\n## Round 1\n\nfirst words\r\n\n\n\n"
                           '## Round 2\n\nsecond words\n\n## Round 3\n\nthird words\n')
    assert 'question' not in owner_words
    observations = [c['stdin'].split('# Checked observations\n\n', 1)[1].split('\n\n# Fixed questions', 1)[0]
                    for c in calls]
    assert len(set(observations)) == 1
    assert 'checked baseline' in observations[0]


@pytest.mark.parametrize('mode,condition', [
    ('other', 'only'), ('empty', 'empty'), ('nonzero', 'exited 7'), ('invalid', 'five questions'),
    ('race', 'expected state'), ('symlink', 'regular'), ('missing', 'regular')])
def test_failed_round_preserves_last_publication(inv, mode, condition):
    first = inv.start(config={'content': '# Published\n'})
    failed = inv.start(2, config={'mode': mode, 'content': '# Rejected\n'})
    assert failed['state'] == 'failed' and failed['owner_questions'] == 0
    assert failed['spec_sha256'] == first['spec_sha256']
    assert condition in json.dumps(failed['failed'])
    assert inv.spec.read_text() == ('external edit\n' if mode == 'race' else '# Published\n')
    assert not Path(inv.calls()[-1]['cwd']).exists()


def test_failed_first_round_can_be_followed_by_another_round(inv):
    failed = inv.start(config={'mode': 'invalid'})
    assert failed['state'] == 'failed' and 'spec_sha256' not in failed
    assert not inv.spec.exists()
    second = inv.start(2, words=['investigate again'])
    assert second['state'] == 'completed'
    assert inv.calls()[1]['initial'] == ''
    assert '(no questions: round 1 failed)' in inv.calls()[1]['stdin']


def test_failed_later_round_keeps_the_published_draft_for_the_next_instance(inv):
    inv.start(config={'content': '# Kept\n'})
    inv.start(2, config={'mode': 'other', 'content': '# Rejected\n', 'questions': ['Valid question?']})
    third = inv.start(3)
    assert third['state'] == 'completed'
    assert inv.calls()[2]['initial'] == '# Kept\n'
    assert '## Round 2\n\n1. Valid question?' in inv.calls()[2]['stdin']


def test_answer_runs_even_without_questions(inv):
    first = inv.start()
    assert first['owner_questions'] == 0
    second = inv.start(2, words=['refine further'])
    assert second['state'] == 'completed'
    assert '## Round 1\n\n(none)' in inv.calls()[1]['stdin']


@pytest.mark.parametrize('case', ['words', 'running', 'dry-run', 'edited', 'ref', 'old', 'missing'])
def test_answer_refusals_write_and_start_nothing(inv, case):
    if case != 'missing':
        inv.start()
        status = inv.status()
        if case in {'running', 'dry-run'}:
            status['state'] = case
        if case == 'old':
            del status['round']
        (inv.directory / 'status.json').write_text(json.dumps(status))
        if case == 'edited':
            inv.spec.write_text('outside edit\n')
        if case == 'ref':
            inv.git('update-ref', 'refs/heads/investigate/topic', inv.git('rev-parse', 'HEAD'))
    before, count = inv.files(), len(inv.calls())
    ref = inv.git('for-each-ref', '--format=%(refname):%(objectname)')
    result = inv.invoke('answer', recorded=['different words'] if case == 'words' else None)
    assert result.returncode != 0
    assert inv.files() == before and len(inv.calls()) == count
    assert inv.git('for-each-ref', '--format=%(refname):%(objectname)') == ref


ADMITTABLE = ('# Topic\n\n## Scope\n\n`README.md` is {}.\n\n## Owned paths\n\n'
              'Derived by `scripts/todo_v3.py admit`.\n\n## Acceptance\n\n`true`\n')


def admission(inv, monkeypatch, paths, message, note=None):
    """What todo_v3.py admit writes and commits: derived bullets, on readmission a note."""
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import todo_v3
    text = todo_v3.execution_header(inv.spec.read_text(), paths=paths)
    inv.spec.write_text(todo_v3.add_note(text, note) if note else text)
    inv.git('add', 'docs/specs/topic.md')
    inv.git('commit', '-qm', message)


@pytest.mark.parametrize('edit', ['none', 'prose', 'bullet', 'uncommitted', 'not-admission'])
def test_an_admitted_spec_continues_and_a_hand_edit_is_refused(inv, monkeypatch, edit):
    # Owner 2026-11-06 (f-ah-20261106-182753): an admitted Spec can be continued by a
    # further /investigate round of the same investigation; any other difference is refused.
    published = ADMITTABLE.format('read')
    inv.start(config={'content': published})
    if edit == 'not-admission':
        admission(inv, monkeypatch, ['README.md'], 'Update docs/specs/topic.md')
    else:
        admission(inv, monkeypatch, ['README.md'], 'Admit docs/specs/topic.md as t-test-000001')
    if edit == 'prose':
        inv.spec.write_text(inv.spec.read_text().replace('is read.', 'is edited.'))
        inv.commit('Readmit t-test-000001: a hand edit under an admission subject')
    if edit == 'bullet':
        inv.spec.write_text(inv.spec.read_text().replace('- `README.md`', '- `README.md`\n- `x.md`'))
        inv.commit('Add a path by hand')
    if edit == 'uncommitted':
        inv.spec.write_text(inv.spec.read_text() + '\n')
    if edit != 'none':
        before, count = inv.files(), len(inv.calls())
        result = inv.invoke('answer', words=['continue'])
        assert result.returncode != 0 and 'expected state' in result.stderr
        assert inv.files() == before and len(inv.calls()) == count
        return
    # The next round is given the Spec as admitted and keeps its bullets.
    admitted = inv.spec.read_text()
    assert admitted != published and '- `README.md`' in admitted
    continued = admitted.replace('is read.', 'is reread.')
    second = inv.start(2, words=['continue'], config={'content': continued})
    assert second['state'] == 'completed'
    assert inv.calls()[1]['initial'] == admitted
    assert inv.spec.read_text() == continued
    # Readmission re-derives those bullets in the new round's Spec and adds its note.
    admission(inv, monkeypatch, ['.gitignore', 'README.md'], 'Readmit t-test-000001: round 2',
              note='Owned paths re-derived on readmission: round 2')
    readmitted = inv.spec.read_text()
    assert '- `.gitignore`\n- `README.md`\n' in readmitted and 'is reread.' in readmitted
    third = inv.start(3, words=['continue again'])
    assert third['state'] == 'completed', third.get('failed')
    assert inv.calls()[2]['initial'] == readmitted


@pytest.mark.parametrize('tracked', [False, True])
def test_brief_refines_an_existing_spec_under_its_own_name(inv, tracked):
    # d-ah-20261105-124214 (f-ah-20261108-045950): /investigate on an existing
    # Spec's name refines that Spec instead of refusing it.
    inv.spec.parent.mkdir(parents=True)
    inv.spec.write_text('# Existing\n')
    if tracked:
        inv.commit('existing Spec')
    status = inv.start(config={'content': '# Refined\n'})
    assert status['state'] == 'completed', status.get('failed')
    assert inv.calls()[0]['initial'] == '# Existing\n'
    assert inv.git('show', status['commit'] + ':docs/specs/topic.md') == '# Existing'
    assert inv.spec.read_text() == '# Refined\n'
    second = inv.start(2, words=['again'], config={'content': '# Refined twice\n'})
    assert second['state'] == 'completed', second.get('failed')
    assert inv.calls()[1]['initial'] == '# Refined\n'


def test_a_hand_edit_during_the_first_refining_round_is_kept(inv):
    inv.spec.parent.mkdir(parents=True)
    inv.spec.write_text('# Existing\n')
    status = inv.start(config={'mode': 'race'})
    assert status['state'] == 'failed' and 'expected state' in status['failed']['claude']
    assert inv.spec.read_text() == 'external edit\n'


@pytest.mark.parametrize('case', ['deleted', 'symlink'])
def test_brief_refuses_a_spec_missing_from_the_tree_or_a_symlink(inv, case):
    inv.spec.parent.mkdir(parents=True)
    inv.spec.write_text('# Existing\n')
    inv.commit('existing Spec')
    inv.spec.unlink()
    if case == 'symlink':
        inv.spec.symlink_to('../../README.md')
    before = inv.files()
    refs = inv.git('for-each-ref', '--format=%(refname):%(objectname)')
    result = inv.invoke()
    assert result.returncode != 0 and inv.files() == before and inv.calls() == []
    assert inv.git('for-each-ref', '--format=%(refname):%(objectname)') == refs


def test_dry_run_writes_round_one_and_starts_nothing(inv):
    result = inv.invoke(extra=['--dry-run'])
    assert result.returncode == 0, result.stderr
    status = inv.status()
    assert status['state'] == 'dry-run' and status['round'] == 1
    assert (inv.directory / 'round-1/brief.md').is_file()
    assert (inv.directory / 'owner-words.md').is_file()
    assert inv.calls() == [] and not inv.spec.exists()


def test_earlier_investigations_still_supply_owner_words(inv):
    legacy = inv.repo / '_dev/explore/legacy'
    legacy.mkdir(parents=True)
    (legacy / 'brief.md').write_text("# Owner's words (verbatim)\n\nOLD WORDS\n\n# Checked observations\n\n[]")
    (legacy / 'owner-answers.md').write_text("# Owner's answers (verbatim)\n\nOLD ANSWERS")
    inv.start()
    assert 'OLD WORDS' in inv.calls()[0]['legacy'] and 'OLD ANSWERS' in inv.calls()[0]['legacy']
    # New-layout investigations supply only their owner-words.md, even without a root brief.md.
    current = inv.repo / '_dev/explore/current'
    current.mkdir()
    (current / 'owner-words.md').write_text("# Owner's words (verbatim)\n\n## Round 1\n\nCURRENT WORDS\n")
    second = inv.start(2)
    assert 'CURRENT WORDS' in inv.git('show', second['commit'] + ':_dev/owner-words/current.md')


def test_removed_mode_and_spec_option_are_not_accepted(inv):
    for args in [['write-spec', '--help'], ['_run-spec', '--help']]:
        result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=inv.repo,
                                text=True, capture_output=True)
        assert result.returncode != 0
    result = inv.invoke(extra=['--spec', 'docs/specs/other.md'])
    assert result.returncode != 0
    assert not inv.directory.exists()


def test_owner_words_default_to_the_latest_command_and_are_never_reused(inv):
    words = ['first\n  words', 'later words']
    result = inv.invoke(words=[], recorded=words)
    assert result.returncode == 0, result.stderr
    inv.finish(1)
    assert '## Round 1\n\nlater words\n' in (inv.directory / 'owner-words.md').read_text()
    before, count = inv.files(), len(inv.calls())
    # The same latest command cannot start another round of any investigation.
    again = inv.invoke('answer', words=[], recorded=words)
    assert again.returncode != 0 and 'already a round of topic' in again.stderr
    assert inv.files() == before and len(inv.calls()) == count
    second = inv.invoke('answer', words=[], recorded=[*words, 'answer words'])
    assert second.returncode == 0, second.stderr
    assert inv.finish(2)['state'] == 'completed'
    assert '## Round 2\n\nanswer words\n' in (inv.directory / 'owner-words.md').read_text()
    none = inv.invoke('answer', words=[], recorded=[])
    assert none.returncode != 0 and 'no human /investigate command' in none.stderr


def test_observations_are_checked_against_the_snapshot_not_the_working_tree(inv):
    (inv.repo / 'README.md').write_text('uncommitted edit\nchecked baseline\n')
    inv.observations.write_text('[{"path":"README.md","line":2,"text":"checked baseline"}]')
    assert inv.invoke().returncode != 0 and not inv.directory.exists()
    inv.observations.write_text('[{"path":"README.md","line":1,"text":"checked baseline"}]')
    # An uncommitted Spec is part of the snapshot, so it can be cited.
    other = inv.repo / 'docs/specs/other.md'
    other.parent.mkdir(parents=True)
    other.write_text('# Other\nvisible line\n')
    inv.observations.write_text('[{"path":"README.md","line":1,"text":"checked baseline"},'
                                '{"path":"docs/specs/other.md","line":2,"text":"visible line"}]')
    result = inv.invoke()
    assert result.returncode == 0, result.stderr
    assert inv.finish(1)['state'] == 'completed'


def test_wait_blocks_until_the_round_ends_and_reports_failure(inv):
    result = inv.invoke(words=['owner\n  words'], extra=['--wait'],
                        config={'questions': ['Q?'], 'content': '# Spec\n\n「owner words」\n'})
    assert result.returncode == 0, result.stderr
    final = json.loads(result.stdout.strip().splitlines()[-1])
    assert final['state'] == 'completed' and final['owner_questions'] == 1
    assert final['questions'] == ['Q?'] and final['owner_words_quoted'] is True
    diff = Path(final['spec_diff']).read_text()
    assert '+「owner words」' in diff and final['spec_diff_lines'] == diff.count('\n')
    unquoted = inv.invoke('answer', words=['not in the Spec'], extra=['--wait'],
                          config={'content': '# Spec\n\n「owner words」\nchanged\n'})
    final = json.loads(unquoted.stdout.strip().splitlines()[-1])
    assert final['owner_words_quoted'] is False and final['questions'] == []
    assert final['owner_words_unquoted'] == ['not in the Spec']
    assert Path(final['spec_diff']).read_text().splitlines()[-1] == '+changed'
    failed = inv.invoke('answer', words=['again'], extra=['--wait'], config={'mode': 'invalid'})
    assert failed.returncode == 1
    assert json.loads(failed.stdout.strip().splitlines()[-1])['state'] == 'failed'
    waited = subprocess.run([sys.executable, str(SCRIPT), 'wait', '--name', 'topic'], cwd=inv.repo,
                            env=inv.env, text=True, capture_output=True)
    assert waited.returncode == 1 and json.loads(waited.stdout)['round'] == 3
    assert json.loads(waited.stdout)['spec_diff_lines'] == 0
    status = inv.status()
    status['state'] = 'running'
    (inv.directory / 'status.json').write_text(json.dumps(status))
    stuck = subprocess.run([sys.executable, str(SCRIPT), 'wait', '--name', 'topic', '--timeout', '0'],
                           cwd=inv.repo, env=inv.env, text=True, capture_output=True)
    assert stuck.returncode == 1 and 'still running' in stuck.stderr


def test_adopt_takes_the_owners_command_spec_and_title(tmp_path, monkeypatch, capsys):
    # Owner 2026-11-03: 「OK Aで入れて」 on /adopt NAME taking admission's words from the transcript.
    # Admission itself is covered elsewhere; this checks what admit is handed, without a clone.
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import todo_v3
    root = tmp_path / 'repo'
    (root / 'docs/specs').mkdir(parents=True)
    (root / 'docs/specs/probe-adopt.md').write_text('# Probe adoption\n\n## Scope\n')
    run = root / '_dev/explore/probe-adopt'
    run.mkdir(parents=True)
    (run / 'status.json').write_text(json.dumps({'state': 'completed', 'spec': 'docs/specs/probe-adopt.md'}))
    transcript = tmp_path / 'session.jsonl'

    def says(*commands):
        transcript.write_text(''.join(json.dumps({'type': 'user', 'origin': {'kind': 'human'}, 'message': {
            'role': 'user', 'content': f'<command-name>/{name}</command-name>\n<command-args>{words}</command-args>'}},
            ensure_ascii=False) + '\n' for name, words in commands), encoding='utf-8')
    handed = []
    monkeypatch.setattr(todo_v3, 'admit', lambda root, spec, **kw: handed.append((spec, kw)) or {'spec': spec})
    monkeypatch.setattr(todo_v3, 'trigger_controller', lambda root: None)
    admit = ['admit', '--root', str(root), '--investigation', 'probe-adopt', '--transcript', str(transcript)]
    for commands in ([('investigate', 'probe-adopt')], [('adopt', 'other-name')]):
        says(*commands)
        assert todo_v3.main(admit) != 0 and '/adopt' in capsys.readouterr().err
    assert todo_v3.main([*admit, '--spec', 'docs/specs/other.md']) != 0
    assert "investigation probe-adopt's Spec" in capsys.readouterr().err
    says(('adopt', 'probe-adopt'), ('adopt', 'probe-adopt 採用'))
    assert todo_v3.main(admit) == 0, capsys.readouterr().err
    assert handed == [('docs/specs/probe-adopt.md', {
        'owner_words': '/adopt probe-adopt 採用', 'why': 'Probe adoption', 'model': 'UNKNOWN', 'acceptance': None,
        'after': [], 'investigation': 'probe-adopt', 'hold': False})]


def test_repository_inventory_and_skill_validation():
    for script, args in [('skills/herdr-ops/scripts/non_grill_inventory.py', []),
                         ('scripts/skillctl.py', ['validate', '--all'])]:
        result = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=ROOT,
                                text=True, capture_output=True)
        assert result.returncode == 0, result.stdout + result.stderr
    for path in [SCRIPT, ROOT / 'skills/investigate/SKILL.md']:
        text = path.read_text()
        assert all(removed not in text for removed in ['write-spec', '_run-spec', 'SPEC_INSTRUCTIONS'])
