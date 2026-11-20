"""Leak boundaries retained by d-ah-20261014-163212, superseded by d-ah-20261019-221320, d-ah-20261019-221545 and the adopted sunset."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
SCANNER = SKILL / 'leak_scan.sh'
PUSH_HOOK = SKILL / 'hooks/pre-push'


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo),
        '-c', 'user.name=Guard', '-c', 'user.email=guard@example.invalid', *args],
        capture_output=True, text=True, check=True).stdout.strip()


def repository(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    git(repo, 'init', '-b', 'main')
    (repo / 'base.md').write_text('public baseline\n')
    git(repo, 'add', 'base.md')
    git(repo, 'commit', '-m', 'Baseline')
    return repo


def test_push_scan_enumerates_deleted_versions_and_every_published_alias(tmp_path):
    """Independent oracle is the union of commit trees, not the hook's rev-list route."""
    repo = repository(tmp_path)
    base = git(repo, 'rev-parse', 'HEAD')
    (repo / 'gone.md').write_text('only in the intermediate commit\n')
    (repo / 'alias.md').write_text('same blob under text and binary names\n')
    git(repo, 'add', '.')
    git(repo, 'commit', '-m', 'Intermediate')
    middle = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'rm', 'gone.md')
    git(repo, 'mv', 'alias.md', 'alias.pdf')
    git(repo, 'commit', '-m', 'Tip')
    tip = git(repo, 'rev-parse', 'HEAD')

    def tree(commit):
        return {tuple(line.split('\t', 1)) for line in git(repo, 'ls-tree', '-r', commit).splitlines()}
    # Metadata is "mode blob oid"; shared baseline objects are already public.
    base_ids = {meta.split()[-1] for meta, path in tree(base)}
    expected = {(path, meta.split()[-1]) for commit in (middle, tip)
                for meta, path in tree(commit) if meta.split()[-1] not in base_ids}
    package = tmp_path / 'hook-package'
    (package / 'hooks').mkdir(parents=True)
    hook = package / 'hooks/pre-push'
    shutil.copyfile(PUSH_HOOK, hook)
    captured = tmp_path / 'records'
    # Boundary double: capture the exact records passed to scanning, without a live push.
    scanner = package / 'leak_scan.sh'
    scanner.write_text('#!/bin/sh\n# --records-from capture\ncp "$2" "$GUARD_RECORDS"\n')
    scanner.chmod(0o700)
    result = subprocess.run(['sh', str(hook), 'origin', 'unused'], cwd=repo,
        input=f'refs/heads/main {tip} refs/heads/main {base}\n',
        env={**os.environ, 'GUARD_RECORDS': str(captured), 'TMPDIR': str(tmp_path)},
        capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    actual = set()
    for record in captured.read_bytes().split(b'\0'):
        if b'\t' not in record:
            continue
        meta, path = record.decode().split('\t', 1)
        parts = meta.split()
        if len(parts) == 3 and parts[1] == 'blob':
            actual.add((path, parts[2]))
    assert actual == expected, 'scan must include deleted history and both names of the aliased blob'


def test_staged_scan_reads_committed_bytes_without_reprinting_private_values(tmp_path):
    """Secret protection is tested on synthetic data and an isolated denylist."""
    repo = repository(tmp_path)
    package = tmp_path / 'scanner-package'
    package.mkdir()
    scanner = package / 'leak_scan.sh'
    shutil.copyfile(SCANNER, scanner)
    shutil.copyfile(SKILL / 'leak_scan.py', package / 'leak_scan.py')
    private = 'GUARD_PRIVATE_VALUE_729518'
    (repo / '.gitignore').write_text('.leak-denylist\n')
    (repo / '.leak-denylist').write_text(private + '\n')
    subject = repo / 'guard.md'
    subject.write_text('public text\n')
    git(repo, 'add', '.gitignore', 'guard.md')
    def scan():
        return subprocess.run(['sh', str(scanner), '--staged'], cwd=repo,
            env={**os.environ, 'TMPDIR': str(tmp_path)}, capture_output=True, text=True)
    assert scan().returncode == 0
    subject.write_text(private + '\n')
    git(repo, 'add', 'guard.md')
    subject.write_text('public text\n')
    before = git(repo, 'write-tree')
    result = scan()
    assert result.returncode == 1, 'staged private bytes must fail even when the working copy is clean'
    assert private not in result.stdout + result.stderr, 'diagnostics cannot reprint private data'
    assert 'GATE: fail' in result.stdout
    assert git(repo, 'write-tree') == before and subject.read_text() == 'public text\n'


def test_no_writes_cli_does_not_cache_git_fixture_in_checkout(tmp_path):
    root = SKILL.parents[1]
    script = Path('harness/leak-check/tests/no_writes.py')
    helper = Path('tests/git_fixtures.py')
    for path in (script, helper):
        (tmp_path / path).parent.mkdir(parents=True)
        shutil.copyfile(root / path, tmp_path / path)

    env = {key: value for key, value in os.environ.items()
           if key not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}
    result = subprocess.run([sys.executable, str(script), '--help'], cwd=tmp_path,
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / 'tests/__pycache__').exists(), 'direct CLI left a fixture import cache'
