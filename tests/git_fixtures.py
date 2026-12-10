
import json
import os
from pathlib import Path
import tempfile

MARK = 'AGENT_HARNESS_GIT_GUARD'
GUARD_DIRECTORY = Path(__file__).resolve().parents[1] / 'harness/git-guard'
CONFIG = '.agent-harness.json'
LOCAL_CONFIG = dict(service='local', main_branch='main', landing_mode='pr')


def unmarked(env=None):
    env = dict(os.environ if env is None else env)
    env.pop(MARK, None)
    return env


def reached_without_mark(monkeypatch):
    monkeypatch.delenv(MARK, raising=False)


def configure(repo):
    Path(repo, CONFIG).write_text(json.dumps(LOCAL_CONFIG) + '\n', encoding='utf-8')


def git_environment(*ceilings):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_CEILING_DIRECTORIES=os.pathsep.join(str(Path(path).resolve()) for path in ceilings),
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_TEMPLATE_DIR='',
               GIT_CONFIG_COUNT='3',
               GIT_CONFIG_KEY_0='core.hooksPath', GIT_CONFIG_VALUE_0='/dev/null',
               GIT_CONFIG_KEY_1='core.excludesFile', GIT_CONFIG_VALUE_1='/dev/null',
               GIT_CONFIG_KEY_2='core.attributesFile', GIT_CONFIG_VALUE_2='/dev/null')
    return env


def isolate_git(monkeypatch, ceiling):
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
