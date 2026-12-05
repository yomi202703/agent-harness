import subprocess

from git_fixtures import git_environment, unmarked


def test_git_fixture_ignores_per_user_attributes(tmp_path, monkeypatch):
    xdg = tmp_path / 'xdg'
    (xdg / 'git').mkdir(parents=True)
    (xdg / 'git/attributes').write_text('*.json working-tree-encoding=UTF-16\n')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(xdg))

    repo = tmp_path / 'repo'
    repo.mkdir()
    env = unmarked(git_environment(tmp_path))
    subprocess.run(['git', 'init', '-q'], cwd=repo, env=env, check=True)
    policy = b'{}\n'
    (repo / '.agent-harness.json').write_bytes(policy)
    staged = subprocess.run(['git', 'add', '.'], cwd=repo, env=env, capture_output=True)
    assert staged.returncode == 0, staged.stderr.decode()
    assert subprocess.check_output(['git', 'show', ':.agent-harness.json'],
                                   cwd=repo, env=env) == policy
