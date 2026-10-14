"""Put the scripts directory on sys.path; build one small git repository per test.

No test here runs a worker CLI, the OS sandbox tool or the live repository:
sandboxed processes are replaced by a plain subprocess runner, workers by
functions that answer the way a worker would, and the subject tree is a
repository this file builds under tmp_path.
"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "seats" / "scripts"))

import codex_client  # noqa: E402
import sandbox  # noqa: E402

AUTHOR = ("-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com", "-c", "commit.gpgsign=false")

CHECK_OK = """import sys, pathlib
p = pathlib.Path(sys.argv[1])
# accepts a file whose every line is non-empty; refuses an empty line
lines = p.read_text().splitlines()
sys.exit(1 if any(not l.strip() for l in lines) else 0)
"""
CHECK_HISTORY = """import subprocess, sys
# reads history: refuses when HEAD's subject is 'bad'
s = subprocess.run(['git', 'log', '-1', '--format=%s'], capture_output=True, text=True).stdout.strip()
sys.exit(1 if s == 'bad' else 0)
"""


def git(repo, *args, check=True, **kw):
    return subprocess.run(["git", "-C", str(repo), *AUTHOR, *args], check=check, capture_output=True,
                          text=True, **kw)


@pytest.fixture(autouse=True)
def _no_real_codex_binary(monkeypatch):
    """codex-ops checks its binary's version before any run; no test runs it."""
    monkeypatch.setattr(codex_client, "check_version", lambda bin="codex", **_: codex_client.TESTED_VERSION)


@pytest.fixture(autouse=True)
def _plain_runner(monkeypatch):
    """Replace the OS sandbox with a plain subprocess so the suite runs anywhere.

    The observation keeps sandbox.run's shape; `sandboxed` is False so a test
    that reads it cannot mistake this for the real boundary.
    """
    def run(argv, *, cwd, env, copy, scratch, timeout_s, max_output_bytes, stdin_bytes=None):
        import time
        started = time.monotonic()
        try:
            proc = subprocess.run(argv, cwd=str(cwd), env=env, input=stdin_bytes or b"",
                                  capture_output=True, timeout=timeout_s)
            code, out, err, timed_out = proc.returncode, proc.stdout, proc.stderr, False
        except subprocess.TimeoutExpired as exc:
            code, out, err, timed_out = None, exc.stdout or b"", exc.stderr or b"", True
        except OSError as exc:
            return {"exit": None, "error": str(exc), "timed_out": False, "stdout_b64": "", "stderr_b64": "",
                    "wall_s": 0.0, "signal": None, "truncated": False, "sandboxed": False, "profile": "none"}
        return {"exit": code if not timed_out else None, "signal": None,
                "wall_s": round(time.monotonic() - started, 3), "timed_out": timed_out,
                "stdout_b64": base64.b64encode(out[:max_output_bytes]).decode(),
                "stderr_b64": base64.b64encode(err[:max_output_bytes]).decode(),
                "truncated": False, "sandboxed": False, "profile": "none"}
    monkeypatch.setattr(sandbox, "run", run)
    monkeypatch.setattr(sandbox, "available", lambda: True)


@pytest.fixture
def repo(tmp_path):
    """A repository with a checker, a history-reading checker and two commits."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "scripts").mkdir()
    (r / "docs").mkdir()
    (r / "scripts" / "check_lines.py").write_text(CHECK_OK)
    (r / "scripts" / "check_head.py").write_text(CHECK_HISTORY)
    (r / "docs" / "notes.txt").write_text("one\ntwo\n")
    (r / "README.md").write_text("# t\n")
    (r / "run.sh").write_text("#!/bin/sh\necho hi\n")
    os.chmod(r / "run.sh", 0o755)
    os.symlink("README.md", r / "link.md")
    git(r, "init", "-q")
    git(r, "add", "-A")
    git(r, "commit", "-q", "--no-verify", "-m", "first")
    (r / "docs" / "notes.txt").write_text("one\ntwo\nthree\n")
    git(r, "add", "-A")
    git(r, "commit", "-q", "--no-verify", "-m", "second")
    return r


@pytest.fixture
def manifest_dir(tmp_path):
    """A manifest beside its fixtures, for the repo fixture's checkers."""
    d = tmp_path / "man"
    (d / "fixtures" / "lines").mkdir(parents=True)
    (d / "fixtures" / "lines" / "accept.txt").write_text("a\nb\n")
    (d / "fixtures" / "lines" / "refuse.txt").write_text("a\n\nb\n")
    (d / "fixtures" / "head" / "accept").mkdir(parents=True)
    (d / "fixtures" / "head" / "accept" / "f").write_text("x")
    (d / "fixtures" / "head" / "refuse").mkdir(parents=True)
    (d / "fixtures" / "head" / "refuse" / "f").write_text("x")
    import json
    man = {
        "version": "manifest-v1",
        "checks": [
            {"id": "lines", "argv": ["python3", "scripts/check_lines.py", "{fixture}"],
             "baseline_argv": ["python3", "scripts/check_lines.py", "docs/notes.txt"],
             "fixture": {"kind": "tree", "accept": "lines/accept.txt", "refuse": "lines/refuse.txt"}},
        ],
    }
    (d / "manifest.json").write_text(json.dumps(man))
    return d


@pytest.fixture
def hooks_dir(tmp_path):
    h = tmp_path / "hooks"
    h.mkdir()
    return h


def b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()
