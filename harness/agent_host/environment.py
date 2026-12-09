"""The Python environment the Supervisor, the checks and the kept tests run on
(docs/specs/agent-host.md item 5).

A virtual environment of Homebrew's Python 3.14, without system site-packages,
made from `harness/requirements.txt`, which pins with `==` every outside package
those import. It lives at `~/.cache/agent-harness/venv/<key>/`, the key a hash of
that file and the full Python version, so trees with the same file share one.
It is made, under a lock of the key, when missing, and made again when its Python
does not start; no other is removed.

    environment.py [--requirements FILE] [--python PYTHON]    make it if missing; print its python
"""
from __future__ import annotations

import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from one_line_parser import OneLineParser  # noqa: E402

HOMEBREW_PYTHON = '/opt/homebrew/opt/python@3.14/bin/python3.14'
REQUIREMENTS = Path(__file__).resolve().parents[1] / 'requirements.txt'
COMPLETE = '.complete'
START_LIMIT = 30


def cache_directory():
    """AGENT_HARNESS_CACHE puts the cache somewhere else: a test's own."""
    return Path(os.environ.get('AGENT_HARNESS_CACHE', '~/.cache/agent-harness')).expanduser() / 'venv'


def clean_environment():
    return {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', '__PYVENV_LAUNCHER__')}


def python_version(python):
    """The full version of a Python, as it tells it."""
    done = subprocess.run([str(python), '-c', 'import sys; print(sys.version)'], capture_output=True, text=True,
                          env=clean_environment(), timeout=START_LIMIT, check=True)
    return done.stdout.strip()


def key(requirements, python=HOMEBREW_PYTHON):
    digest = hashlib.sha256()
    digest.update(Path(requirements).read_bytes())
    digest.update(b'\0' + python_version(python).encode())
    return digest.hexdigest()[:16]


def environment_directory(requirements=REQUIREMENTS, python=HOMEBREW_PYTHON):
    return cache_directory() / key(requirements, python)


def python_in(directory):
    return Path(directory) / 'bin' / 'python'


def starts(directory):
    """Whether the environment's Python starts, and what making it left is whole."""
    python = python_in(directory)
    if not python.exists() or not (Path(directory) / COMPLETE).exists():
        return False
    try:
        return subprocess.run([str(python), '-c', 'pass'], capture_output=True, env=clean_environment(),
                              timeout=START_LIMIT).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def make(directory, requirements, python):
    directory = Path(directory)
    if directory.exists():
        # This key's own environment, which does not start: made again.
        shutil.rmtree(directory)
    subprocess.run([str(python), '-m', 'venv', str(directory)], check=True, env=clean_environment(),
                   capture_output=True, text=True)
    extra = os.environ.get('AGENT_HARNESS_PIP_ARGS', '').split()
    done = subprocess.run([str(python_in(directory)), '-m', 'pip', 'install', '--disable-pip-version-check', '-q',
                           '-r', str(requirements), *extra], env=clean_environment(), capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f'pip install -r {requirements} ended {done.returncode}: {done.stderr.strip()[-400:]}')
    (directory / COMPLETE).write_text(python_version(python_in(directory)) + '\n')


def ensure(requirements=REQUIREMENTS, python=HOMEBREW_PYTHON):
    """The environment's python, made first when missing or when it does not start."""
    directory = environment_directory(requirements, python)
    if starts(directory):
        return python_in(directory)
    cache_directory().mkdir(parents=True, exist_ok=True)
    with open(cache_directory() / (directory.name + '.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not starts(directory):
            make(directory, requirements, python)
    return python_in(directory)


def main(argv=None):
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument('--requirements', type=Path, default=REQUIREMENTS)
    parser.add_argument('--python', default=HOMEBREW_PYTHON)
    args = parser.parse_args(argv)
    try:
        print(ensure(args.requirements, args.python))
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'environment: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
