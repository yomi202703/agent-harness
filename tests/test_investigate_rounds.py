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
