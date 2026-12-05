"""The environment of the tests, and the settings of their disposable repositories."""

import json
import os
from pathlib import Path
import tempfile

# A test runs as an agent session does (docs/specs/real-env-tests.md items 1-2):
# its environment holds the mark, and the first git on PATH is the guard of the
# tree the test stands in.
MARK = 'AGENT_HARNESS_GIT_GUARD'
GUARD_DIRECTORY = Path(__file__).resolve().parents[1] / 'harness/git-guard'
# What the guard looks for at the top of a repository's main worktree.
CONFIG = '.agent-harness.json'
LOCAL_CONFIG = dict(service='local', main_branch='main', landing_mode='pr')


def unmarked(env=None):
    """ENV, by default this process's, without the mark: what the git by which a
    test or its helpers set up or read their repositories runs in."""
    env = dict(os.environ if env is None else env)
    env.pop(MARK, None)
    return env


def reached_without_mark(monkeypatch):
    """For a test of a use that reaches the function it calls without the mark: a
    script removed the mark as it started, or the Supervisor, whose environment
    lacks it, runs the function or started the script (item 3)."""
    monkeypatch.delenv(MARK, raising=False)


def configure(repo):
    """Make REPO, a main worktree a harness script or function runs git in, a configured one."""
    Path(repo, CONFIG).write_text(json.dumps(LOCAL_CONFIG) + '\n', encoding='utf-8')


def git_environment(*ceilings):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    # Ceilings stop discovery at the parents of the fixture trees. A .git
    # directory or worktree pointer inside a fixture still takes precedence.
    # An explicit git -c can select the hook under test.
    env.update(GIT_CEILING_DIRECTORIES=os.pathsep.join(str(Path(path).resolve()) for path in ceilings),
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_TEMPLATE_DIR='',
               GIT_CONFIG_COUNT='3',
               GIT_CONFIG_KEY_0='core.hooksPath', GIT_CONFIG_VALUE_0='/dev/null',
               GIT_CONFIG_KEY_1='core.excludesFile', GIT_CONFIG_VALUE_1='/dev/null',
               GIT_CONFIG_KEY_2='core.attributesFile', GIT_CONFIG_VALUE_2='/dev/null')
    return env


def isolate_git(monkeypatch, ceiling):
    """Give a test the environment of an agent session, apart from this machine's git settings."""
    # Tools under test create their own temporary directories beside pytest's tree.
    env = git_environment(ceiling, tempfile.gettempdir())
    for key in os.environ.keys() - env.keys():
        monkeypatch.delenv(key)
    for key, value in env.items():
        if key.startswith('GIT_'):
            monkeypatch.setenv(key, value)
    monkeypatch.setenv(MARK, '1')
    others = [entry for entry in os.environ.get('PATH', os.defpath).split(os.pathsep)
              if entry != str(GUARD_DIRECTORY)]
    monkeypatch.setenv('PATH', os.pathsep.join([str(GUARD_DIRECTORY), *others]))
