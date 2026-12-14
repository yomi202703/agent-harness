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
