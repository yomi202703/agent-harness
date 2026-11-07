"""Idea-stage TODO rows and the main-checkout Spec guard.

Owner, 2026-11-07: 「todoってstatusがまだ構想段階ならspecなしでも受け入れるんじゃないの？
違うのかいな？違うんだったらmainがそれを受け入れるように修正するべき、statusを追加するべきだと
思う。そしてspecをmainが書くことを禁止するスクリプトを用意するべきだ。」
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

WORDS = 'continue の結果を待ってから考える'


def human(content, stamp='2026-11-07T03:00:00.000Z', **entry):
    return json.dumps({'type': 'user', 'timestamp': stamp, 'origin': {'kind': 'human'},
                       'message': {'role': 'user', 'content': content}, **entry}, ensure_ascii=False)


def clone_of_root(tmp_path):
    """A clone whose commits run no hooks; the queue guard is called explicitly."""
    clone = tmp_path / 'clone'
    subprocess.run(['git', 'clone', '-q', str(ROOT), str(clone)], check=True)
    hooks = tmp_path / 'no-hooks'
    hooks.mkdir()
    subprocess.run(['git', '-C', str(clone), 'config', 'core.hooksPath', str(hooks)], check=True)
    return clone


def transcript_file(tmp_path, *lines):
    path = tmp_path / 'session.jsonl'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def queue(clone):
    return [json.loads(line) for line in (clone / 'docs/TODO.jsonl').read_text().splitlines()]


def staged_clean(clone, todo_v3, paths):
    import check_todo
    subprocess.run(['git', '-C', str(clone), 'add', '--', *paths], check=True)
    result = check_todo.check_file(clone / todo_v3.QUEUE, staged=True)
    assert (result.violations, result.errors) == ((), ())


def test_an_idea_row_is_accepted_and_never_ready(tmp_path, monkeypatch):
    clone = clone_of_root(tmp_path)
    import todo_v3
    import check_todo
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    existing_ideas = {r['id'] for r in queue(clone) if r['status'] == 'idea'}
    transcript = transcript_file(
        tmp_path,
        human(f'これはTODOとして残して。{WORDS}'),
        human('agent-written words', origin={'kind': 'tool'}),
        human('a summary', isCompactSummary=True),
        json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': 'not owner'}}))
    # Words the owner did not type are refused before anything is written.
    for words in ('agent-written words', 'a summary', 'not owner', 'invented'):
        with pytest.raises(todo_v3.V3Error, match='verbatim'):
            todo_v3.idea(clone, transcript, words=words)
    assert {r['id'] for r in queue(clone) if r['status'] == 'idea'} == existing_ideas
    row = todo_v3.idea(clone, transcript, words=WORDS)
    assert {k: row[k] for k in ('spec', 'status', 'owner_words', 'owner_date')} == {
        'spec': None, 'status': 'idea', 'owner_words': WORDS,
        'owner_date': __import__('datetime').datetime.fromisoformat(
            '2026-11-07T03:00:00+00:00').astimezone().strftime('%Y-%m-%d')}
    assert row in queue(clone)
    subject = subprocess.run(['git', '-C', str(clone), 'log', '-1', '--format=%s'],
                             capture_output=True, text=True, check=True).stdout.strip()
    assert subject == f"Record idea row {row['id']} in the owner's words"
    # check_todo accepts the queue holding it, the working file and the commit alike.
    assert check_todo.check_file(clone / 'docs/TODO.jsonl', staged=False).violations == ()
    assert todo_v3.main(['validate', '--root', str(clone)]) == 0
    # Never handed to a lane: not ready, no contract, brief, acceptance or owner wait.
    assert row['id'] not in {r['id'] for r in todo_v3.ready_rows(clone)}
    with pytest.raises(todo_v3.V3Error, match='not executable'):
        todo_v3.contract_for(clone, row['id'], 'idea-1', committed=False)
    with pytest.raises(todo_v3.V3Error, match='idea row'):
        todo_v3.worker_brief(clone, row['id'])
    assert todo_v3.main(['acceptance', '--root', str(clone), '--row', row['id']]) == 1
    with pytest.raises(todo_v3.V3Error, match='idea row'):
        todo_v3.register_input(clone, [row['id']], 'LANDING', 'd', 'r', ['e'])
    # Without --owner-words the latest human message is taken whole.
    whole = todo_v3.idea(clone, transcript_file(tmp_path, human('全文のアイデア')))
    assert whole['owner_words'] == '全文のアイデア'
    # An idea row cannot be opened or given a Spec by hand.
    for change in ({'status': 'open'}, {'status': 'blocked', 'reason': 'x'}):
        with pytest.raises(todo_v3.V3Error, match='no Spec'):
            todo_v3.update(clone / 'docs/TODO.jsonl', row['id'], change)


def test_an_adopted_idea_row_becomes_open_with_its_spec_and_a_dropped_one_keeps_none(tmp_path, monkeypatch):
    clone = clone_of_root(tmp_path)
    import todo_v3
    from harness.supervisor import supervisor
    # This guard exercises idea adoption; the live peer check has its own
    # resident integration guard. Supply that external service's answer here.
    monkeypatch.setattr(supervisor, 'caller_identity', lambda: {
        'runtime': 'codex', 'session': 'idea-fixture', 'key': 'codex:idea-fixture'})
    monkeypatch.delenv('CLAUDE_CODE_SESSION_ID', raising=False)
    monkeypatch.setattr(todo_v3, 'trigger_controller', lambda root: None)
    transcript = transcript_file(tmp_path, human(WORDS), human('もう一つ'))
    first = todo_v3.idea(clone, transcript, words=WORDS)
    second = todo_v3.idea(clone, transcript, words='もう一つ')
    before = len(queue(clone))
    # The investigation the owner started for the idea, and its Spec.
    name = 'idea-probe'
    run = clone / '_dev/explore' / name
    run.mkdir(parents=True)
    (run / 'status.json').write_text(json.dumps({'state': 'completed', 'spec': f'docs/specs/{name}.md'}))
    (clone / f'docs/specs/{name}.md').write_text(
        '# Idea probe\n\n## Scope\n\n- `scripts/todo_v3.py` is unchanged; this is a probe.\n\n'
        '## Owned paths\n\n## Acceptance\n\n`python3 scripts/todo_v3.py validate`\n')
    with transcript.open('a', encoding='utf-8') as stream:
        stream.write(human(f'<command-name>/adopt</command-name><command-args>{name}</command-args>') + '\n')
    real_commit = todo_v3.commit_paths

    def guarded_commit(root, paths, message):
        staged_clean(clone, todo_v3, paths)
        real_commit(root, paths, message)

    monkeypatch.setattr(todo_v3, 'commit_paths', guarded_commit)
    # --row needs the investigation and an idea row.
    with pytest.raises(todo_v3.V3Error, match='--investigation'):
        todo_v3.admit(clone, f'docs/specs/{name}.md', owner_words='w', why='w', hold=True,
                      idea_row=first['id'])
    open_row = next(r for r in queue(clone) if r['status'] == 'open')
    assert todo_v3.main(['admit', '--root', str(clone), '--investigation', name, '--transcript',
                         str(transcript), '--row', open_row['id']]) == 1
    assert todo_v3.main(['admit', '--root', str(clone), '--investigation', name, '--transcript',
                         str(transcript), '--row', first['id']]) == 0
    rows = queue(clone)
    adopted = next(r for r in rows if r['id'] == first['id'])
    assert len(rows) == before
    assert {k: adopted[k] for k in ('spec', 'status', 'reason', 'owner_words')} == {
        'spec': f'docs/specs/{name}.md', 'status': 'open', 'reason': '', 'owner_words': WORDS}
    assert first['id'] in {r['id'] for r in todo_v3.ready_rows(clone)}
    subject = subprocess.run(['git', '-C', str(clone), 'log', '-1', '--format=%s'],
                             capture_output=True, text=True, check=True).stdout.strip()
    assert subject == f"Admit docs/specs/{name}.md as {first['id']} (idea row adopted)"
    # An idea row is dropped like any row, keeping its words and no Spec.
    dropped = todo_v3.drop(clone, second['id'], '要らない')
    assert {k: dropped[k] for k in ('spec', 'status', 'owner_words')} == {
        'spec': None, 'status': 'dropped', 'owner_words': 'もう一つ'}
    assert todo_v3.main(['validate', '--root', str(clone)]) == 0


def guard_repo(tmp_path):
    main = tmp_path / 'main'
    main.mkdir()
    subprocess.run(['git', 'init', '-q', '-b', 'main', str(main)], check=True)
    (main / 'harness/hooks').mkdir(parents=True)
    shutil.copy(ROOT / 'harness/hooks/spec_guard.py', main / 'harness/hooks/spec_guard.py')
    (main / 'docs/specs').mkdir(parents=True)
    (main / 'docs/specs/a.md').write_text('# a\n')
    subprocess.run(['git', '-C', str(main), 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(main), '-c', 'core.hooksPath=/dev/null', 'commit', '-q', '-m', 'init'],
                   check=True)
    lane = tmp_path / 'lane'
    subprocess.run(['git', '-C', str(main), 'worktree', 'add', '-q', '-b', 'lane/x', str(lane)], check=True)
    return main, lane


def guard(main, tool, value, cwd):
    tool_input = {'command': value} if tool == 'Bash' else {'file_path': value}
    payload = json.dumps({'tool_name': tool, 'tool_input': tool_input, 'cwd': str(cwd)})
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    return subprocess.run([sys.executable, str(main / 'harness/hooks/spec_guard.py')], input=payload,
                          capture_output=True, text=True, env=env)


def test_the_guard_refuses_a_main_session_spec_write_and_lets_the_scripts_through(tmp_path):
    main, lane = guard_repo(tmp_path)
    refused = [
        ('Write', 'docs/specs/new.md', main),
        ('Edit', str(main / 'docs/specs/a.md'), tmp_path),
        ('MultiEdit', str(main / 'docs/specs/a.md'), main),
        ('Bash', 'echo x > docs/specs/a.md', main),
        ('Bash', 'echo x >> docs/specs/a.md', main),
        ('Bash', "cat > docs/specs/new.md <<'EOF'\n## Scope\nEOF", main),
        ('Bash', "sed -i '' 's/a/b/' docs/specs/a.md", main),
        ('Bash', 'printf x | tee -a docs/specs/a.md', main),
        ('Bash', f'cp {tmp_path}/x.md docs/specs/', main),
        ('Bash', f'mv {tmp_path}/x.md docs/specs/new.md', main),
        ('Bash', f'cd {main} && echo x > docs/specs/a.md', tmp_path),
    ]
    allowed = [
        ('Bash', 'python3 scripts/investigate.py brief --name new --owner-words w --transcript t', main),
        ('Bash', 'python3 scripts/investigate.py answer --name a --owner-words w --transcript t', main),
        ('Bash', 'python3 scripts/todo_v3.py admit --spec docs/specs/a.md --investigation a --transcript t', main),
        ('Bash', 'cat docs/specs/a.md; sed -n 1,3p docs/specs/a.md; cp docs/specs/a.md /tmp/a.md', main),
        ('Write', 'docs/specs/a.md', lane),
        ('Bash', 'echo x > docs/specs/a.md', lane),
        ('Write', str(main / 'docs/a.md'), main),
    ]
    for tool, value, cwd in refused:
        result = guard(main, tool, value, cwd)
        assert result.returncode == 2 and 'spec-guard: blocked' in result.stderr, (tool, value)
    for tool, value, cwd in allowed:
        result = guard(main, tool, value, cwd)
        assert (result.returncode, result.stderr) == (0, ''), (tool, value)


def test_the_guard_is_registered_for_every_tool_it_refuses():
    import tomllib
    config = tomllib.loads((ROOT / 'harness/config/hooks.toml').read_text())
    entry = next(h for h in config['hooks'] if h['id'] == 'spec-guard')
    assert entry['script'] == 'harness/hooks/spec_guard.py' and entry['claude_events'] == ['PreToolUse']
    assert set(entry['matchers']['PreToolUse'].split('|')) == {'Bash', 'Write', 'Edit', 'MultiEdit'}
