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
import json, os, sys, time
from pathlib import Path
config = json.loads(Path(os.environ['FAKE_CONFIG']).read_text())
text = sys.stdin.read()
spec = Path('docs/specs/topic.md')
bare = sys.argv[sys.argv.index('--tools') + 1] == 'Read,Glob,WebSearch,WebFetch'
logfile = Path(os.environ['FAKE_LOG'])
previous = [json.loads(line) for line in logfile.read_text().splitlines()] if logfile.exists() else []
with Path(os.environ['FAKE_LOG']).open('a') as log:
    log.write(json.dumps({'argv': sys.argv[1:], 'stdin': text, 'cwd': os.getcwd(),
                          'bare': bare,
                          'words': Path('_dev/owner-words/topic.md').read_text()
                          if Path('_dev/owner-words/topic.md').exists() else None,
                          'initial': spec.read_bytes().decode('utf-8'),
                          'legacy': Path('_dev/owner-words/legacy.md').read_text()
                          if Path('_dev/owner-words/legacy.md').exists() else None}) + '\n')
if bare:
    attempts = config.get('bare', [{}])
    index = sum(c['bare'] for c in previous)
    attempt = attempts[min(index, len(attempts) - 1)]
    if attempt.get('gate'):
        until = time.monotonic() + 60
        while not Path(attempt['gate']).exists() and time.monotonic() < until:
            time.sleep(.01)
    if attempt.get('refuse_next'):
        import subprocess
        subprocess.run(['git', 'update-ref', 'refs/heads/investigate/topic', 'HEAD'],
                       cwd=Path(os.environ['REPOSITORY_SPEC']).parents[2], check=True)
    mode = attempt.get('mode')
    if mode == 'nonzero':
        sys.exit(9)
    if mode == 'error':
        print(json.dumps({'is_error': True}))
        sys.exit(0)
    if mode == 'malformed':
        print('not JSON')
        sys.exit(0)
    if mode == 'change':
        Path('README.md').write_text('bare wrote a file')
    if mode == 'change-spec':
        spec.write_text('bare changed the Spec')
    answer = attempt.get('answer', {'findings': attempt.get('findings', [])})
    print(json.dumps({'type': 'result', 'is_error': False, 'structured_output': answer}))
    sys.exit(0)
rounds = config.get('rounds')
if rounds:
    index = sum(not c['bare'] for c in previous)
    config = {**config, **rounds[min(index, len(rounds) - 1)]}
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
                    'REPOSITORY_SPEC': str(self.spec), 'PYTHONDONTWRITEBYTECODE': '1',
                    # The disposable clones of this temporary repository keep its
                    # disabled hooks rather than the machine's global ones.
                    'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.hooksPath',
                    'GIT_CONFIG_VALUE_0': '/dev/null'}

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

    def calls(self, bare=False):
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return [c for c in calls if c['bare'] == bare]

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
        end = time.monotonic() + 60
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
        'brief.md', 'claude.json', 'report.md', 'runner.log', 'status.json'}
    assert status['bare'] == {'state': 'skipped'} and inv.calls(bare=True) == []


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
    assert 'bare' not in failed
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
        assert all(word not in text for word in ['.tla', 'TLC', 'Quint', 'Alloy'])
    assert not (ROOT / 'scripts/spec_model_check.py').exists()
    rows = [json.loads(line) for line in (ROOT / 'docs/TODO.jsonl').read_text().splitlines()]
    row = next(row for row in rows if row['id'] == 't-ah-20261105-141932')
    assert row['status'] == 'dropped'
    assert '1 investigate-formal-spec の行は捨てる。' in row['reason']


def bare_finding(kind='design-gap', text='Missing recovery case\nwith detail.'):
    return {'kind': kind, 'finding': text,
            'spec': {'path': 'docs/specs/topic.md', 'line': 1, 'text': '# Spec'},
            'sources': [{'path': 'README.md', 'line': 1, 'text': 'checked baseline'},
                        {'path': 'README.md', 'line': 1, 'text': 'not present'},
                        {'url': 'https://docs.example.invalid/cli', 'quote': 'official text\nverbatim'}]}


def test_bare_reads_only_the_published_spec_and_repository(inv):
    status = inv.start(words=['PRIVATE OWNER WORDS'], config={'content': '# Spec\r\n'})
    assert status['bare'] == {'state': 'completed', 'findings': 0, 'attempts': 1}
    assert status['auto_round'] == 0
    investigator, bare = inv.calls()[0], inv.calls(bare=True)[0]
    assert bare['cwd'] != investigator['cwd'] and bare['initial'] == '# Spec\r\n'
    assert not Path(bare['cwd']).exists() and not Path(investigator['cwd']).exists()
    argv, other = bare['argv'], investigator['argv']
    assert argv[argv.index('--tools') + 1] == 'Read,Glob,WebSearch,WebFetch'
    assert argv[argv.index('--allowedTools') + 1:argv.index('--permission-mode')] == [
        'Read', 'Glob', 'WebSearch', 'WebFetch']
    assert all(rule not in ' '.join(argv) for rule in ['Edit', 'Write', 'Bash'])
    for option in ['--model', '--output-format', '--permission-mode', '--setting-sources']:
        assert argv[argv.index(option) + 1] == other[other.index(option) + 1]
    for flag in ['--safe-mode', '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence']:
        assert flag in argv and flag in other
    sys.path.insert(0, str(ROOT / 'scripts'))
    import investigate
    assert json.loads(argv[argv.index('--json-schema') + 1]) == investigate.BARE_SCHEMA
    text = bare['stdin']
    assert text == investigate.BARE_BRIEF.replace('{spec}', 'docs/specs/topic.md')
    assert text == (inv.directory / 'round-1/bare-brief.md').read_text()
    for word in ['contradiction', 'unworkable', 'design-gap', 'latest official documentation', 'WebFetch']:
        assert word in text
    for word in ['PRIVATE OWNER WORDS', 'checked baseline', 'owner_questions', 'looked_at', 'report.md']:
        assert word not in text
    assert not (inv.directory / 'round-2').exists()


def test_bare_keeps_the_round_running_and_answer_refused(inv):
    gate = inv.path / 'release-bare'
    result = inv.invoke(config={'bare': [{'gate': str(gate)}]})
    assert result.returncode == 0, result.stderr
    until = time.monotonic() + 60
    while not inv.calls(bare=True) and time.monotonic() < until:
        time.sleep(.02)
    try:
        assert inv.calls(bare=True) and inv.status()['state'] == 'running'
        assert inv.status()['spec_sha256'] == hashlib.sha256(inv.spec.read_bytes()).hexdigest()
        before = inv.files()
        refused = inv.invoke('answer', words=['too early'])
        assert refused.returncode == 1 and 'only a completed or failed' in refused.stderr
        assert inv.files() == before
    finally:
        gate.touch()
    assert inv.finish(1)['bare']['state'] == 'completed'


@pytest.mark.parametrize('bad', [
    {'findings': [{k: v for k, v in bare_finding().items() if k != 'kind'}]},
    {'findings': [bare_finding('unknown')]},
    {'findings': [{k: v for k, v in bare_finding().items() if k != 'spec'}]},
    {'findings': [{**bare_finding(), 'sources': [{'url': 'file:///tmp/no', 'quote': 'no'}]}]},
    {'findings': [], 'extra': True},
])
def test_invalid_bare_answers_are_retried(inv, bad):
    status = inv.start(config={'bare': [{'answer': bad}, {}]})
    assert status['state'] == 'completed'
    assert status['bare'] == {'state': 'completed', 'findings': 0, 'attempts': 2}
    assert len(inv.calls(bare=True)) == 2
    assert json.loads((inv.directory / 'round-1/bare-1.json').read_text()) == bad


@pytest.mark.parametrize('modes', [
    ['nonzero'], ['invalid'], ['change'], ['change-spec'], ['error'], ['malformed'],
    ['nonzero', 'change'], ['change', 'nonzero'],
])
def test_bare_failures_retry_fresh_clones_without_republishing(inv, modes):
    attempts = [{'answer': {'findings': 'invalid'}} if mode == 'invalid' else {'mode': mode}
                for mode in modes] + [{}]
    status = inv.start(config={'content': '# Published\n', 'bare': attempts})
    assert status['bare'] == {'state': 'completed', 'findings': 0, 'attempts': len(attempts)}
    assert inv.spec.read_text() == '# Published\n'
    assert status['spec_sha256'] == hashlib.sha256(inv.spec.read_bytes()).hexdigest()
    calls = inv.calls(bare=True)
    assert len(calls) == len(attempts) and len({c['cwd'] for c in calls}) == len(attempts)
    assert all(c['initial'] == '# Published\n' and not Path(c['cwd']).exists() for c in calls)


def test_three_failed_bare_attempts_block_admission_only(inv):
    status = inv.start(config={'content': '# Published\n', 'bare': [
        {'mode': 'nonzero'}, {'answer': {}}, {'mode': 'change'}]})
    assert status['state'] == 'completed' and status['bare']['state'] == 'failed'
    assert status['bare']['attempts'] == 3 and len(status['bare']['failed']) == 3
    assert 'exited 9' in status['bare']['failed'][0]
    assert 'findings list' in status['bare']['failed'][1]
    assert 'modify no file' in status['bare']['failed'][2]
    assert len(inv.calls(bare=True)) == 3
    assert inv.spec.read_text() == '# Published\n'
    assert status['spec_sha256'] == hashlib.sha256(inv.spec.read_bytes()).hexdigest()
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3
    with pytest.raises(todo_v3.V3Error, match='topic.*failed bare'):
        todo_v3.completed_investigation(inv.repo, 'topic')
    following = inv.start(2, config={'questions': ['Owner?']})
    assert following['bare'] == {'state': 'skipped'}
    todo_v3.completed_investigation(inv.repo, 'topic')
    completed = inv.start(3)
    assert completed['bare']['state'] == 'completed'
    todo_v3.completed_investigation(inv.repo, 'topic')


def test_findings_start_a_round_without_owner_words_or_a_completed_gap(inv):
    finding = bare_finding()
    gate = inv.path / 'release-round-two'
    assert inv.invoke(words=['original words'], config={'bare': [
        {'findings': [finding]}, {'gate': str(gate)}]}).returncode == 0
    until = time.monotonic() + 60
    observed = []
    while time.monotonic() < until:
        observed.append(inv.status())
        if len(inv.calls(bare=True)) == 2:
            break
        time.sleep(.005)
    try:
        assert len(inv.calls(bare=True)) == 2
        assert all(s['state'] == 'running' for s in observed)
        status = inv.status()
        assert status['round'] == 2 and status['auto_round'] == 1 and status['state'] == 'running'
        first = json.loads((inv.directory / 'round-1/status.json').read_text())
        assert first['state'] == 'completed' and first['bare']['findings'] == 1
        words = (inv.directory / 'owner-words.md').read_text()
        assert words == "# Owner's words (verbatim)\n\n## Round 1\n\noriginal words\n"
        assert inv.calls(bare=True)[1]['words'] == words
        brief = inv.calls()[1]['stdin']
        assert '# Findings of the bare checks\n\n## Round 1\n\n1. ' in brief
        assert brief.index('# Questions the investigators asked') < brief.index('# Findings of the bare checks')
        saved = json.loads((inv.directory / 'round-1/bare-findings.json').read_text())[0]
        assert saved['kind'] == finding['kind'] and saved['finding'] == finding['finding']
        assert {k: v for k, v in saved['spec'].items() if k != 'status'} == finding['spec']
        assert saved['spec']['status'] == 'source-match'
        assert [s['status'] for s in saved['sources']] == ['source-match', 'source-mismatch', 'web-unchecked']
        assert json.dumps(saved, ensure_ascii=False) in brief
        assert "## Round 2\n\noriginal words" not in brief
    finally:
        gate.touch()
    status = inv.finish(2)
    sys.path.insert(0, str(ROOT / 'scripts'))
    import investigate
    assert investigate.round_summary(inv.repo, inv.directory, status)['owner_words_unquoted'] == []


def test_findings_stop_after_three_automatic_rounds_and_can_be_admitted(inv):
    status = inv.start(config={'bare': [{'findings': [bare_finding()]}]})
    assert status['round'] == 4 and status['auto_round'] == 3 and status['state'] == 'completed'
    assert status['next_round'] == {'limit': 3} and status['bare']['findings'] == 1
    assert len(inv.calls()) == len(inv.calls(bare=True)) == 4
    assert not (inv.directory / 'round-5').exists()
    for n in range(1, 5):
        saved = json.loads((inv.directory / f'round-{n}/status.json').read_text())
        assert saved['round'] == n and saved['auto_round'] == n - 1
    sys.path.insert(0, str(ROOT / 'scripts'))
    import todo_v3
    todo_v3.completed_investigation(inv.repo, 'topic')
    status = inv.start(5, words=['new owner words'])
    assert status['auto_round'] == 0 and status['round'] == 5


def test_refused_automatic_start_preserves_the_completed_round(inv):
    status = inv.start(config={'bare': [{'findings': [bare_finding()], 'refuse_next': True}]})
    assert status['state'] == 'completed' and status['round'] == 1
    assert 'investigation ref' in status['next_round']['failed']
    assert len(inv.calls()) == 1 and len(inv.calls(bare=True)) == 1


def test_later_briefs_show_every_bare_outcome(inv):
    inv.start()
    inv.start(2, config={'bare': [{'mode': 'nonzero'}]})
    inv.start(3, config={'questions': ['Owner?']})
    inv.start(4, config={'mode': 'invalid'})
    inv.start(5)
    brief = inv.calls()[-1]['stdin'].split('# Findings of the bare checks\n\n', 1)[1]
    for expected in ['## Round 1\n\n(none)',
                     '## Round 2\n\n(no findings: the bare check of round 2 failed)',
                     '## Round 3\n\n(no bare check: round 3 asked the owner)',
                     '## Round 4\n\n(no bare check: round 4 failed)']:
        assert expected in brief
