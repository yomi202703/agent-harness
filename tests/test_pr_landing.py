import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import pytest
from git_fixtures import configure, reached_without_mark, unmarked
import repo_policy as P
from pr_landing_support import (ROOT, address, commit, confirm, git, load_integrate, repo, run, stage, write)


def test_todo_tool_refuses_an_invalid_config_as_its_own_error(repo):
    write(repo, 'docs/TODO.jsonl', '')
    (repo / P.CONFIG).write_text('{broken')
    result = run(repo, sys.executable, str(ROOT / 'scripts/todo_v3.py'), 'validate', '--lane', 'demo', check=False)
    assert result.returncode == 1 and 'ERROR: invalid .agent-harness.json' in result.stderr
    assert 'Traceback' not in result.stderr


def test_lane_branched_before_the_confirmed_tip_may_publish(repo, monkeypatch):
    reached_without_mark(monkeypatch)
    lane_base = git(repo, 'rev-parse', 'HEAD')
    stage(repo, 'docs/specs/later.md', 'main moved\n')
    commit(repo)
    confirm(repo)
    git(repo, 'checkout', '-qb', 'lane/x', lane_base)
    stage(repo, 'docs/specs/lane.md', 'lane work\n')
    load_integrate().publication_ready(repo, P.settings(repo), commit(repo))


def test_publication_scan_drops_only_the_pushers_own_identity(repo, monkeypatch):
    reached_without_mark(monkeypatch)
    git(repo, 'config', 'user.name', 'Pat Doe')
    git(repo, 'config', 'user.email', address('pat.doe.work'))
    stage(repo, 'a.txt', 'plain content\n')
    own = commit(repo)
    P.publication_scan(repo, [own])
    stage(repo, 'b.txt', 'plain content\n')
    git(repo, '-c', 'user.email=' + address('someone.else.real'),
        'commit', '-qm', 'Other author')
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])


def test_collaborator_push_drops_identities_the_remote_already_holds(repo, monkeypatch):
    reached_without_mark(monkeypatch)
    git(repo, 'config', 'user.name', 'Owner Person')
    git(repo, 'config', 'user.email', address('owner.person.real'))
    stage(repo, 'a.txt', 'plain content\n')
    published = commit(repo)
    git(repo, 'config', 'user.email', address('collab.person.real'))
    with pytest.raises(P.PolicyError, match='leak scan'):
        P.publication_scan(repo, ['HEAD'])
    git(repo, 'update-ref', 'refs/remotes/origin/main', published)
    confirm(repo)
    git(repo, 'switch', '-qc', 'lane/collab')
    stage(repo, 'b.txt', 'plain content\n')
    commit(repo)
    P.publication_scan(repo, ['HEAD'])


def test_main_moving_a_file_into_docs_remakes_the_pr_head(repo):
    write(repo, 'harness/tool.py', ''.join(f'{n}\n' for n in range(50)))
    base = commit(repo)
    pushed = git(repo, 'commit-tree', git(repo, 'rev-parse', 'HEAD^{tree}'), '-p', base, '-m', 'PR head')
    git(repo, 'mv', 'harness/tool.py', 'docs/tool.py')
    main = commit(repo)
    assert load_integrate().moved_beyond_records(repo, pushed, main)
