"""Leak boundaries retained by d-ah-20261014-163212, superseded by d-ah-20261019-221320, d-ah-20261019-221545 and the adopted sunset."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
SCANNER = SKILL / 'leak_scan.sh'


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
