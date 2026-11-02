"""Owner-approved whole-file budget guarantees (outside-check-oversized-file.md)."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import outside_check as O


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()


@pytest.fixture
def repository(tmp_path):
    repo = tmp_path / 'repo'
    (repo / 'docs/specs').mkdir(parents=True)
    git(repo, 'init', '-q')
    git(repo, 'config', 'core.hooksPath', '/dev/null')
    (repo / 'docs/specs/check.md').write_text('# Check\nReview the change.\n')
    (repo / 'docs/TODO.jsonl').write_text(json.dumps({'id': 'row', 'spec': 'docs/specs/check.md'}) + '\n')
    (repo / 'change.txt').write_text('before\n')
    return repo


def commit(repo):
    git(repo, 'add', '.')
    git(repo, '-c', 'user.name=Guard', '-c', 'user.email=guard@example.invalid', 'commit', '-qm', 'fixture')
    return git(repo, 'rev-parse', 'HEAD')


def run_check(monkeypatch, tmp_path, repo, base, head, client, replies, header_extra=''):
    calls = []

    def reply(text, directory, session):
        calls.append((text, str(directory), session))
        assert len(text.encode('utf-8')) <= O.CONVERSATION_BUDGET_BYTES
        return replies[len(calls) - 1]

    def codex(text, **kwargs):
        directory = kwargs['cwd'].parent
        answer = reply(text, directory, kwargs['resume'])
        return O.cx.Run(payload=answer, thread_id=str(directory))

    def opus(argv, *, stdin, timeout, cwd, env):
        flag = '--resume' if '--resume' in argv else '--session-id'
        session = argv[argv.index(flag) + 1]
        answer = reply(stdin, Path(cwd).parent, session)
        return 0, json.dumps({'session_id': session, 'structured_output': answer}), ''

    monkeypatch.setattr(O.cx, 'run_exec', codex)
    monkeypatch.setattr(O, 'run_process', opus)
    monkeypatch.setattr(O, 'forget_opus_session', lambda session: None)
    out = tmp_path / 'outside'
    out.mkdir()
    header, files, summary = O.material_sections(repo, base, head, 'row', '', reads=client == 'opus')
    header += header_extra
    result = {}
    args = SimpleNamespace(worktree=repo, commit=head, timeout_ms=10000)
    O.rally(client, args, header, files, summary, out, result)
    journal = json.loads((out / 'rally.json').read_text())
    assert result['findings'] == []
    assert all(part['complete'] or part.get('split', {}).get('complete') for part in journal['conversations'])
    return calls, journal, summary


DONE = {'complete': True, 'findings': [], 'need': []}


@pytest.mark.parametrize('client', ['codex', 'opus'])
@pytest.mark.parametrize('body', ['LARGE-MARK\n' + 'x' * 1_100_000,
                                  'LARGE-MARK\n' + '界' * 330_000], ids=['over-budget', 'shared-context'])
def test_requested_file_that_cannot_fit_is_answered_unavailable(monkeypatch, tmp_path, repository, client, body):
    repo = repository
    (repo / 'large.txt').write_text(body, encoding='utf-8')
    (repo / 'small.txt').write_text('WHOLE-SMALL\n')
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    need = {'complete': False, 'findings': [], 'need': ['large.txt', 'small.txt']}
    calls, journal, _ = run_check(monkeypatch, tmp_path, repo, base, head, client, [need, DONE],
                                 header_extra='\nSHARED CONTEXT\n' + 'h' * 20000)
    assert len(calls) == 2 and calls[0][1] == calls[1][1]
    text = calls[1][0]
    assert 'UNAVAILABLE large.txt' in text and 'too large to send whole' in text
    assert str(len(body.encode('utf-8'))) in text and str(O.CONVERSATION_BUDGET_BYTES) in text
    assert 'LARGE-MARK' not in text and 'WHOLE-SMALL\n' in text
    turn = journal['conversations'][0]['turns'][0]
    assert 'too large to send whole' in turn['answered_unavailable']['large.txt']
    assert journal['conversations'][0]['turns'][1]['supplied_paths'] == ['large.txt', 'small.txt']


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_file_that_fits_is_sent_whole_from_commit(monkeypatch, tmp_path, repository, client):
    repo = repository
    body = 'WHOLE-START\n' + 'x' * 600_000 + '\nWHOLE-END\n'
    (repo / 'file.txt').write_text(body)
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    (repo / 'file.txt').write_text('WRONG WORKTREE')
    need = {'complete': False, 'findings': [], 'need': ['file.txt']}
    calls, _, _ = run_check(monkeypatch, tmp_path, repo, base, head, client, [need, DONE])
    assert body in calls[1][0] and 'WRONG WORKTREE' not in calls[1][0]
    assert 'UNAVAILABLE file.txt' not in calls[1][0]


@pytest.mark.parametrize('client', ['codex', 'opus'])
@pytest.mark.parametrize('path', ['large.txt', 'docs/specs/check.md'])
def test_changed_oversized_file_is_listed_without_its_diff(monkeypatch, tmp_path, repository, client, path):
    repo = repository
    base = commit(repo)
    body = 'CHANGED-LARGE-MARK\n' + ('x' * 70 + '\n') * 16000
    (repo / path).write_text(body)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert 'CHANGED-LARGE-MARK' not in text
    assert f'UNAVAILABLE {path}' in text and 'too large to send whole' in text
    assert str(len(body.encode())) in text and '+after\n' in text
    assert path in summary['omitted']


def test_unavailable_answer_stays_in_requesting_conversation_when_other_file_splits(monkeypatch, tmp_path, repository):
    repo = repository
    (repo / 'large.txt').write_text('LARGE-MARK' + 'x' * 1_100_000)
    body = 'FIT-START\n' + 'x' * 450_000 + '\nFIT-END\n'
    (repo / 'fit.txt').write_text(body)
    (repo / 'prior.txt').write_text('p' * 200_000)
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    need = {'complete': False, 'findings': [], 'need': ['large.txt', 'fit.txt']}
    prior = {'complete': False, 'findings': [], 'need': ['prior.txt']}
    calls, journal, _ = run_check(monkeypatch, tmp_path, repo, base, head, 'codex', [prior, need, DONE, DONE],
                                 header_extra='\n' + 'h' * 400_000)
    assert len(calls) == 4
    assert calls[0][1] == calls[2][1] != calls[3][1]
    assert 'UNAVAILABLE large.txt' in calls[2][0] and 'LARGE-MARK' not in calls[2][0]
    assert body in calls[3][0]
    assert journal['conversations'][0]['split']['complete'] is True


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_changed_file_whose_diff_cannot_fit_is_listed(monkeypatch, tmp_path, repository, client):
    repo = repository
    (repo / 'data.txt').write_text(''.join(f'old-{i:07d}-' + 'a' * 60 + '\n' for i in range(8000)))
    base = commit(repo)
    (repo / 'data.txt').write_text(''.join(f'new-{i:07d}-' + 'b' * 60 + '\n' for i in range(8000)))
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert 'UNAVAILABLE data.txt' in text and '+after' in text and 'new-0000000' not in text
    assert 'data.txt' in summary['omitted']


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_changed_files_whose_combined_diff_cannot_fit_stay_whole(monkeypatch, tmp_path, repository, client):
    repo = repository
    base = commit(repo)
    (repo / 'a.txt').write_text('A-START\n' + ('a' * 70 + '\n') * 8500 + 'A-END\n')
    (repo / 'b.txt').write_text('B-START\n' + ('b' * 70 + '\n') * 8500 + 'B-END\n')
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE] * 4)
    text = '\n'.join(call[0] for call in calls)
    assert '+after' in calls[0][0] and summary['omitted'] == []
    assert 'UNAVAILABLE a.txt' not in text and 'UNAVAILABLE b.txt' not in text
    if client == 'codex':
        assert len(calls) == 2
        for mark in ('a', 'b'):
            assert f'+{mark.upper()}-START\n' + (f'+{mark * 70}\n') * 8500 + f'+{mark.upper()}-END\n' in text
    else:
        assert 'DIFFS NOT IN THE SHARED DIFF' in calls[0][0]


def test_unavailable_notice_is_answered_in_the_asking_conversation_within_budget(monkeypatch, tmp_path, repository):
    repo = repository
    (repo / 'large.txt').write_text('LARGE-MARK' + 'x' * 1_100_000)
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    header, _, _ = O.material_sections(repo, base, head, 'row', '')
    first = len(O.prompt(header + '\n\nEND OF MATERIAL.').encode())
    fill = {'complete': False, 'findings': [], 'need': ['fill.txt']}
    large = {'complete': False, 'findings': [], 'need': ['large.txt']}
    answer = len(json.dumps(fill))
    frame = len(O.prompt(f'FURTHER MATERIAL (same judged commit):\n\nREQUESTED FILE fill.txt (full text at {head}):\n'
                         '\n\nEND OF FURTHER MATERIAL.').encode())
    for slack in (500, 1500, 4000, O.NOTICE_RESERVE_BYTES + 4000):
        # A fill request leaves the asking conversation `slack` bytes before
        # it asks for a file too large for any conversation.
        (repo / 'fill.txt').write_text('f' * (O.CONVERSATION_BUDGET_BYTES - first - 2 * answer - frame - slack))
        tip = commit(repo)
        (repo / 'change.txt').write_text(f'after {slack}\n')
        commit(repo)
        directory = tmp_path / f'slack-{slack}'
        directory.mkdir()
        calls, journal, _ = run_check(monkeypatch, directory, repo, base, tip, 'codex', [fill, large, DONE, DONE])
        assert all(c['bytes'] <= O.CONVERSATION_BUDGET_BYTES for c in journal['conversations']), slack
        asked = [index for index, call in enumerate(calls) if 'UNAVAILABLE large.txt' in call[0]]
        assert len(asked) == 1 and calls[asked[0]][1] == calls[asked[0] - 1][1], slack
        assert all('answered_unavailable' not in c.get('split', {}) for c in journal['conversations']), slack


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_deleted_file_names_count_toward_the_conversation_budget(monkeypatch, tmp_path, repository, client):
    repo = repository
    (repo / 'gone').mkdir()
    for index in range(400):
        (repo / 'gone' / (f'{index:04d}-' + 'n' * 60)).write_text('x\n')
    base = commit(repo)
    for path in (repo / 'gone').iterdir():
        path.unlink()
    (repo / 'big.txt').write_text(('b' * 70 + '\n') * 13000)
    head = commit(repo)
    calls, _, _ = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE] * 4)
    assert 'DELETED FILES' in calls[0][0]


def test_authority_that_cannot_fit_beside_the_header_is_listed(tmp_path, repository):
    """An authority that fits beside the row alone but not beside deleted names."""
    repo = repository
    (repo / 'gone').mkdir()
    for i in range(400):
        (repo / 'gone' / (f'{i:04d}-' + 'n' * 60)).write_text('x\n')
    base = commit(repo)
    for p in (repo / 'gone').iterdir():
        p.unlink()
    over = []
    for client in ('codex', 'opus'):
        for size in range(O.CONVERSATION_BUDGET_BYTES - 50_000, O.CONVERSATION_BUDGET_BYTES - 15_000, 2_500):
            (repo / 'docs/specs/check.md').write_text('# Check\n' + 'z' * size)
            head = commit(repo)
            reads = client == 'opus'
            header, files, _ = O.material_sections(repo, base, head, 'row', '', reads=reads)
            parts = (['\n\n'.join([header, *files, O.MATERIAL_END])] if reads
                     else O.material_parts(header, files))
            for part in parts:
                n = len(O.prompt(part, reads=reads).encode())
                if n > O.CONVERSATION_BUDGET_BYTES:
                    over.append((client, size, n))
    assert over == []


def filled_repository(repo, need_count_pad):
    """Filler unchanged at base so the shared header stays small."""
    probe_base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    probe_head = commit(repo)
    header, _, _ = O.material_sections(repo, probe_base, probe_head, 'row', '')
    first = len(O.prompt(header + '\n\nEND OF MATERIAL.').encode())
    (repo / 'change.txt').write_text('before\n')
    fill = {'complete': False, 'findings': [], 'need': ['fill.txt']}
    answer = len(json.dumps(fill))
    frame = len(O.prompt(f'FURTHER MATERIAL (same judged commit):\n\nREQUESTED FILE fill.txt (full text at {probe_head}):\n'
                         '\n\nEND OF FURTHER MATERIAL.').encode())
    (repo / 'fill.txt').write_text('f' * (O.CONVERSATION_BUDGET_BYTES - first - 2 * answer - frame
                                          - O.NOTICE_RESERVE_BYTES - need_count_pad))
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    return base, head, fill


def test_notice_batch_longer_than_the_reserve_keeps_the_budget(monkeypatch, tmp_path, repository):
    """Notices that cannot fit in the asking conversation travel with the split."""
    repo = repository
    paths = [f'missing/{i:04d}-' + 'm' * 80 for i in range(200)]
    missing = {'complete': False, 'findings': [], 'need': paths}
    base, head, fill = filled_repository(repo, len(json.dumps(missing)))
    calls, journal, _ = run_check(monkeypatch, tmp_path, repo, base, head, 'codex', [fill, missing] + [DONE] * 4)
    assert all(c['bytes'] <= O.CONVERSATION_BUDGET_BYTES for c in journal['conversations']), \
        [c['bytes'] for c in journal['conversations']]
    first = journal['conversations'][0]
    assert 'answered_unavailable' in first['split']


def test_successive_notice_turns_keep_the_budget(monkeypatch, tmp_path, repository):
    """Notice turns that spend the reserve never overflow."""
    repo = repository
    for i in range(6):
        (repo / f'large{i}.txt').write_text('LARGE' + 'x' * 1_100_000)
    pad = 'p' * 5000
    asks = [{'complete': False, 'findings': [{'severity': 'minor', 'path': 'a', 'line': 1, 'finding': pad}],
             'need': [f'large{i}.txt']} for i in range(6)]
    base, head, fill = filled_repository(repo, 0)
    calls, journal, _ = run_check(monkeypatch, tmp_path, repo, base, head, 'codex', [fill, *asks] + [DONE] * 8)
    assert all(c['bytes'] <= O.CONVERSATION_BUDGET_BYTES for c in journal['conversations']), \
        [c['bytes'] for c in journal['conversations']]


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_non_ascii_oversized_changed_file_is_listed(monkeypatch, tmp_path, repository, client):
    repo = repository
    base = commit(repo)
    body = 'CHANGED-LARGE-MARK\n' + ('x' * 70 + '\n') * 16000
    (repo / '資料.txt').write_text(body)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert 'CHANGED-LARGE-MARK' not in text and 'UNAVAILABLE 資料.txt' in text
    assert '資料.txt' in summary['omitted']


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_non_utf8_oversized_changed_file_is_listed(monkeypatch, tmp_path, repository, client):
    repo = repository
    base = commit(repo)
    (repo / 'latin.txt').write_bytes(('caf\xe9 LATIN-MARK\n' * 80_000).encode('latin-1'))
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert 'LATIN-MARK' not in text and f'UNAVAILABLE latin.txt: {16 * 80_000} bytes' in text
    assert 'latin.txt' in summary['omitted']


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_authority_with_oversized_rewrite_diff_is_listed(monkeypatch, tmp_path, repository, client):
    """A changed authority whose text fits but whose rewrite diff cannot is listed, not sent whole."""
    repo = repository
    spec = repo / 'docs/specs/check.md'
    spec.write_text('# Check\n' + ''.join(f'old-{i:07d}-' + 'a' * 40 + '\n' for i in range(9000)))
    base = commit(repo)
    spec.write_text('# Check\n' + ''.join(f'new-{i:07d}-' + 'b' * 40 + '\n' for i in range(9000)))
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert 'new-0008999-' not in text and 'UNAVAILABLE docs/specs/check.md' in text
    assert 'docs/specs/check.md' in summary['omitted']


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_fitting_changed_authority_is_sent_whole(monkeypatch, tmp_path, repository, client):
    """A changed authority that fits with its own small diff is sent whole, not counted twice."""
    repo = repository
    spec = repo / 'docs/specs/check.md'
    lines = ['# Check\n'] + [f'line-{i:07d}-' + 'a' * 40 + '\n' for i in range(11000)]
    spec.write_text(''.join(lines))
    base = commit(repo)
    lines[5000] = 'EDITED-LINE\n'
    spec.write_text(''.join(lines))
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    assert 'docs/specs/check.md' not in summary['omitted']
    assert 'line-0010999-' in calls[0][0]


def test_pr_body_sections_count_toward_the_budget(monkeypatch, tmp_path, repository):
    """round.py's PR-body check adds RECORDS and PR BODY to the header before any file is sized."""
    import round as R
    repo = repository
    base = commit(repo)
    (repo / 'big.txt').write_text(''.join(f'b-{i:07d}-' + 'c' * 40 + '\n' for i in range(9000)))
    head = commit(repo)
    body = tmp_path / 'PR_BODY.md'
    body.write_text('## Why\nx\n')
    records = tmp_path / 'records.json'
    records.write_text(json.dumps({'pad': 'r' * 560_000}))
    texts = []

    def fake_main(argv):
        header, files, _ = O.material_sections(repo, base, head, 'row', '')
        assert 'PR BODY (PR_BODY.md' in header
        texts.extend(O.prompt('\n\n'.join([O.part_note(9, 9), header, f, O.part_end(9, 9)])) for f in files or [''])

    monkeypatch.setattr(O, 'main', fake_main)
    monkeypatch.setattr(O, 'prompt', O.prompt)
    monkeypatch.setattr(O, 'material_sections', O.material_sections)
    R.body_check_main(['--pr-body', str(body), '--pr-records', str(records)])
    assert texts and all(len(text.encode('utf-8')) <= O.CONVERSATION_BUDGET_BYTES for text in texts)


def test_authority_document_names_count_in_the_opus_header(monkeypatch, tmp_path, repository):
    """The DOCUMENTS THE AUTHORITY NAMES list closes an Opus header and counts in its fit check."""
    repo = repository
    names = [f'docs/ref/{i:04d}-' + 'n' * 110 + '.md' for i in range(250)]
    (repo / 'docs/ref').mkdir()
    for name in names:
        (repo / name).write_text('ref\n')
    refs = '# Check\n' + '\n'.join(names) + '\n'
    spec = repo / 'docs/specs/check.md'
    spec.write_text(refs)
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    header, _, _ = O.material_sections(repo, base, head, 'row', '', reads=True)
    bare = header.rsplit('\n\nDOCUMENTS THE AUTHORITY NAMES', 1)[0]

    def pad(size):
        return ('pad ' * (size // 4 + 1))[:size]
    low, high = 0, O.CONVERSATION_BUDGET_BYTES
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if O.file_fits(bare + pad(middle), '', reads=True) else (low, middle - 1)
    # The authority fits beside the header alone, but not beside the names it adds.
    spec.write_text(refs + pad(low - 100) + '\n')
    base = commit(repo)
    (repo / 'change.txt').write_text('again\n')
    head = commit(repo)
    _, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, 'opus', [DONE])
    assert 'docs/specs/check.md' in summary['omitted']


def test_opus_followup_of_fitting_files_keeps_the_budget(monkeypatch, tmp_path, repository):
    repo = repository
    (repo / 'a.txt').write_text('A-MARK\n' + 'a' * 600_000)
    (repo / 'b.txt').write_text('B-MARK\n' + 'b' * 600_000)
    base = commit(repo)
    (repo / 'change.txt').write_text('after\n')
    head = commit(repo)
    need = {'complete': False, 'findings': [], 'need': ['a.txt', 'b.txt']}
    calls, journal, _ = run_check(monkeypatch, tmp_path, repo, base, head, 'opus', [need, DONE, DONE])
    assert all(record['bytes'] <= O.CONVERSATION_BUDGET_BYTES for record in journal['conversations'])
    sent = ''.join(text for text, _, _ in calls)
    assert 'A-MARK\n' + 'a' * 600_000 in sent and 'B-MARK\n' + 'b' * 600_000 in sent


@pytest.mark.parametrize('client', ['codex', 'opus'])
def test_small_edit_to_oversized_file_keeps_its_diff(monkeypatch, tmp_path, repository, client):
    repo = repository
    lines = ['x' * 70 + '\n'] * 16000
    (repo / 'large.txt').write_text('LARGE-MARK\n' + ''.join(lines))
    base = commit(repo)
    lines[8000] = 'EDITED-LINE\n'
    (repo / 'large.txt').write_text('LARGE-MARK\n' + ''.join(lines))
    head = commit(repo)
    calls, _, summary = run_check(monkeypatch, tmp_path, repo, base, head, client, [DONE])
    text = calls[0][0]
    assert '+EDITED-LINE' in text
    assert 'UNAVAILABLE large.txt' in text and 'LARGE-MARK' not in text
    assert 'large.txt' in summary['omitted']
