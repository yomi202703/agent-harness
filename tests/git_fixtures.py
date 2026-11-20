"""Git settings shared by disposable repositories and their subprocesses."""

import os
from pathlib import Path
import tempfile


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
    # Tools under test create their own temporary directories beside pytest's tree.
    env = git_environment(ceiling, tempfile.gettempdir())
    for key in os.environ.keys() - env.keys():
        monkeypatch.delenv(key)
    for key, value in env.items():
        if key.startswith('GIT_'):
            monkeypatch.setenv(key, value)
