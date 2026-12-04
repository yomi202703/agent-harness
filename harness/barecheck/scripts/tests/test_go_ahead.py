"""Guards of docs/specs/spec-form.md: what the go-ahead takes, and what the
reviewer's copy of the repository holds."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/barecheck/scripts")]
import bare
import investigate
import investigation_states

SPEC = ("# example\n\n## Aim\n\n## Scope\n\nx\n\n## Judged by the owner\n\n## Preconditions\n\n"
        "## Constraints\n\n## Non-goals\n\n## Follow-ups\n")


def commit_all(repo):
    for args in (["init", "-q"], ["add", "-A", "-f"],
                 ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "Initial",
                  "--allow-empty"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True)


def test_approved_is_taken_only_for_a_text_whose_last_review_found_nothing(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    commit_all(repo)
    (directory / "example.md").write_text(SPEC)
    status = directory / "status.json"
    status.write_text(json.dumps({"idea_row": "test-row", "spec": "docs/specs/example.md", "draft": True,
                                  "agent_state": "escalation"}))
    requests = []
    monkeypatch.setattr(investigation_states, "hand_over", requests.append)
    monkeypatch.setattr(investigation_states, "supervisor_rows", lambda: ([], []))
    monkeypatch.setattr(investigation_states, "adoption_request", lambda *args: {"kind": "adopt"})
    monkeypatch.setattr(investigation_states, "start_review",
                        lambda *args: pytest.fail("a go-ahead started a review"))
    args = SimpleNamespace(name="example", state="approved", words="go ahead")
    read = investigation_states.sha(investigation_states.review_text(repo, "example", json.loads(status.read_text())))
    history = directory / "bare-history.json"
    before = status.read_text()
    for entries in ([],
                    [{"findings": [{"finding": "one", "line": 1}], "spec_sha256": read}],
                    [{"findings": [], "spec_sha256": "of another text"}]):
        history.write_text(json.dumps(entries))
        with pytest.raises(investigate.Refused):
            investigation_states.state(args, repo)
        assert status.read_text() == before, "a refused go-ahead changed the investigation"
        assert not requests
    history.write_text(json.dumps([{"findings": [], "spec_sha256": read}]))
    assert investigation_states.state(args, repo) == {"state": "adopting"}
    assert requests == [{"kind": "adopt"}]


def test_the_reviewers_copy_leads_to_no_file_it_may_not_read(tmp_path):
    repo = tmp_path / "repo"
    (tmp_path / "outside").write_text("another file of the disk")
    for name in ("docs/specs/a.md", "_dev/archive/b.md", "AGENTS.md", "source/kept.py", "source/docs/kept.md"):
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    os.symlink("AGENTS.md", repo / "CLAUDE.md")
    os.symlink(tmp_path / "outside", repo / "source/leaves")
    os.symlink("../source/leaves", repo / "source/leaves-through")
    os.symlink("kept.py", repo / "source/stays")
    commit_all(repo)
    review = tmp_path / "review"
    (review / "work").mkdir(parents=True)
    copy = review / "work/repository"

    bare.copy_repository(repo, "HEAD", copy)

    held = sorted(path.relative_to(copy).as_posix() for path in copy.rglob("*") if not path.is_dir())
    assert held == ["source/docs/kept.md", "source/kept.py", "source/leaves", "source/leaves-through",
                    "source/stays"]
    inside = copy.resolve()
    leaving = [name for name in held if not (copy / name).resolve().is_relative_to(inside)]
    assert not leaving, "the copy leads out of itself"
    assert (copy / "source/stays").is_symlink()
