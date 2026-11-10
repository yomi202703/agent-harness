"""Guards for scripts/record_evidence.py (docs/specs/hand-steps.md Finished 1)."""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = "tests/test_add.py::test_add"
WORDS = "owner: 「keep it」"
TEST = "from src.calc import add\n\n\ndef test_add():\n    assert add(2, 2) == 4\n"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def recorder():
    return load("record_evidence")


def git(root, *args):
    return subprocess.run(("git", "-C", str(root)) + args, check=True,
                          capture_output=True, text=True).stdout.strip()


def commit(root, body):
    (root / "src/calc.py").write_text(f"def add(a, b):\n    return {body}\n")
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com", "commit", "-qm", body)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    git(tmp_path, "init", "-q", str(root))
    (tmp_path / "hooks").mkdir()
    git(root, "config", "core.hooksPath", str(tmp_path / "hooks"))
    (root / "src/__init__.py").write_text("")
    (root / "tests/EVIDENCE.jsonl").write_text(
        json.dumps({"base": "4b825dc642cb6eb9a060e54bf8d69288fbee4904"}) + "\n")
    red = commit(root, "a - b")
    commit(root, "a + b")
    (root / "tests/test_add.py").write_text(TEST)
    return root, red


def run(recorder, root, red, *extra):
    return recorder.main([GUARD, "--red", red, "--root", str(root), *extra])


def test_line_is_appended_and_accepted_by_the_check(recorder, repo):
    root, red = repo
    assert run(recorder, root, red, "--owner-words", WORDS, "--source", "src/calc.py") == 0
    line = json.loads((root / "tests/EVIDENCE.jsonl").read_text().splitlines()[1])
    assert line["contract"] == WORDS
    assert line["red"]["rev"].startswith(red)
    assert line["green"]["guard_blob"] == git(root, "hash-object", "tests/test_add.py")
    assert line["green"]["source_blobs"] == {"src/calc.py": git(root, "hash-object", "src/calc.py")}
    assert load("check_test_evidence").check_root(root).returncode == 0
    assert "record-evidence-" not in git(root, "worktree", "list")


def test_no_owner_words_writes_nothing(recorder, repo):
    root, red = repo
    before = (root / "tests/EVIDENCE.jsonl").read_text()
    assert run(recorder, root, red, "--owner-words", "  ") == 1
    assert (root / "tests/EVIDENCE.jsonl").read_text() == before


def test_red_run_that_passes_writes_nothing(recorder, repo, capsys):
    root, _ = repo
    before = (root / "tests/EVIDENCE.jsonl").read_text()
    assert run(recorder, root, "HEAD", "--owner-words", WORDS) == 1
    assert "RED run passed" in capsys.readouterr().err
    assert (root / "tests/EVIDENCE.jsonl").read_text() == before


def test_green_run_that_fails_writes_nothing(recorder, repo, capsys):
    root, red = repo
    (root / "src/calc.py").write_text("def add(a, b):\n    return a * b + 1\n")
    before = (root / "tests/EVIDENCE.jsonl").read_text()
    assert run(recorder, root, red, "--owner-words", WORDS) == 1
    assert "GREEN run did not pass" in capsys.readouterr().err
    assert (root / "tests/EVIDENCE.jsonl").read_text() == before


def test_guard_with_a_line_is_refused(recorder, repo, capsys):
    root, red = repo
    assert run(recorder, root, red, "--owner-words", WORDS) == 0
    before = (root / "tests/EVIDENCE.jsonl").read_text()
    assert run(recorder, root, red, "--owner-words", WORDS) == 1
    assert "already has a line" in capsys.readouterr().err
    assert (root / "tests/EVIDENCE.jsonl").read_text() == before
