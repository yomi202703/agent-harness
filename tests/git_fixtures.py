"""Git settings shared by disposable repositories and their subprocesses."""

import os
from pathlib import Path


def git_environment(ceiling):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    # A ceiling stops discovery at the parent of the fixture trees. A .git
    # directory or worktree pointer inside a fixture still takes precedence.
    # An explicit git -c can select the hook under test.
    env.update(GIT_CEILING_DIRECTORIES=str(Path(ceiling).resolve()),
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_TEMPLATE_DIR='',
               GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.hooksPath',
               GIT_CONFIG_VALUE_0='/dev/null')
    return env


def isolate_git(monkeypatch, ceiling):
    env = git_environment(ceiling)
    for key in os.environ.keys() - env.keys():
        monkeypatch.delenv(key)
    for key, value in env.items():
        if key.startswith('GIT_'):
            monkeypatch.setenv(key, value)
