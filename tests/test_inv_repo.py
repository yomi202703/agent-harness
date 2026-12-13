"""docs/specs/inv-repo.md: `todo_v3.py idea` prints the row before its landing runs a child, and the Spec
holds `## Repository`, which the template fills and the form check checks by rule."""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm")]
sys.path.insert(0, str(ROOT))
from test_inv_toolkit import FIRST, repo, spec_text  # noqa: F401 (repo is a fixture)
from test_main_skill import load_main, make_repo  # noqa: F401 (machine is autouse)
from test_main_skill import machine  # noqa: F401
import investigate as I
import records
import todo_v3
from harness.supervisor import hosted

CHATTY = "[SCAN-SET] a line of the child that landing runs"
SITE = f"""
import subprocess, sys
sys.path.insert(0, {str(ROOT / "scripts")!r})
if sys.argv and sys.argv[0].endswith("todo_v3.py"):
    import land_records
    landed = land_records.land_quietly

    def land_quietly(tree):
        done = landed(tree)
        subprocess.run(["echo", {CHATTY!r}])
        return done

    land_records.land_quietly = land_quietly
"""


def chatty_landing(tmp_path, monkeypatch):
    """Every `todo_v3.py` run lands through a child that writes a line to the standard output it inherits, as
    the leak scan does in a repository hosted on GitHub or Bitbucket."""
    site = tmp_path / "chatty"
    site.mkdir()
    (site / "sitecustomize.py").write_text(SITE, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(filter(None, [str(site), os.environ.get("PYTHONPATH")])))


def test_idea_prints_its_row_first_to_a_pipe_whatever_landing_prints(tmp_path, monkeypatch):
    repository = make_repo(tmp_path / "repo")
    chatty_landing(tmp_path, monkeypatch)
    done = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "idea", "--root", str(repository),
                           "--summary=A matter for the pipe."], cwd=repository, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    row = json.loads(lines[0])
    assert row["id"].startswith("t-ah-") and CHATTY in lines[1:], done.stdout


def test_main_inv_with_a_summary_starts_the_investigation_on_the_row_it_recorded(tmp_path, monkeypatch):
    repository = make_repo(tmp_path / "repo")
    chatty_landing(tmp_path, monkeypatch)
    module = load_main()
    ran = []

    def run(path, *args, cwd, **kwargs):
        ran.append((Path(path).name, [a for a in args if not a.endswith("understanding.md")], cwd))
        return 0

    monkeypatch.setattr(module, "run", run)
    monkeypatch.chdir(repository)
    (tmp_path / "given").write_text("summary: A matter to investigate.\nThe understanding.\n", encoding="utf-8")
    with (tmp_path / "given").open(encoding="utf-8") as stream:
        monkeypatch.setattr(sys, "stdin", stream)
        assert module.main(["inv", "topic"]) == 0
    identity = next(row["id"] for row in records.current_rows(repository)
                    if row.get("summary") == "A matter to investigate.")
    assert ran == [("investigate.py", ["start", "--understanding", "--args=topic", "--idea-row", identity],
                    repository)]


def started_under_home(repo, monkeypatch):
    monkeypatch.setenv("HOME", str(repo.root.parent))
    return "~/" + repo.root.name


def test_a_started_investigation_draft_names_its_repository_from_the_home(repo, monkeypatch):
    root = repo.root
    expected = started_under_home(repo, monkeypatch)
    monkeypatch.setattr(I, "herdr_call", lambda script, argv, cwd: {"tab_id": "t", "pane_id": "p",
                                                                    "attempt_id": "a"})
    monkeypatch.setattr(I, "bind_session", lambda *a, **k: None)
    I.launch(root, "fresh", FIRST, "understanding", [], {"provider": "claude", "model": "m", "effort": "high"},
             {"session": "main", "runtime": "claude"})
    draft = (root / "_dev/explore/fresh/fresh.md").read_text(encoding="utf-8")
    assert f"## Aim\n\n## Repository\n\n{expected}\n\n## Scope" in draft and "{repository}" not in draft
    assert expected == "~/repo"
    assert repository_passes(draft, "fresh")


def test_the_agent_hosts_draft_names_its_repository_from_the_home(repo, monkeypatch):
    root = repo.root
    expected = started_under_home(repo, monkeypatch)
    agent = SimpleNamespace(id="agent", path=root, start={"vendor": "claude"})
    hosted.record_investigator(root, "hosted", SimpleNamespace(agent=agent))
    draft = (root / "_dev/explore/hosted/hosted.md").read_text(encoding="utf-8")
    assert f"## Aim\n\n## Repository\n\n{expected}\n\n## Scope" in draft and "{repository}" not in draft
    assert repository_passes(draft, "hosted")


def repository_passes(draft, name):
    """The form check has nothing to say of the draft's `## Repository`, as of its other sections it has."""
    return not any(each.startswith("## Repository") for each in todo_v3.spec_form_breaks(draft, name))


FORM = ("# example\n\n## Aim\n\n{section}## Scope\n\nx\n\n## Verification\n\n- Owner: look\n\n## Preconditions\n\n"
        "## Constraints\n\n## Non-goals\n")


def home():
    return os.path.expanduser("~").rstrip("/")


def accepted(section):
    HOME = home()
    held = [line for line in section.split("\n") if line.strip()]
    if len(held) != 1:
        return False
    line = held[0]
    if not (line.startswith("/") or line.startswith("~/")):
        return False
    return not (line.startswith("/") and (line == HOME or line.startswith(HOME + "/")))


def sections(count=400):
    HOME = home()
    generator = random.Random(20261214)
    pieces = ["/", "~/", "~", "x", "path", "a b", "`/x`", "- ", "## ", "/x/y", HOME, HOME + "/", HOME + "/z",
              "../", "/~/", " ", "\t"]
    for _ in range(count):
        lines = ["".join(generator.choice(pieces) for _ in range(generator.randint(0, 4)))
                 for _ in range(generator.randint(0, 3))]
        yield "\n".join(lines) + "\n" if any(lines) else "\n"
    yield from ["/\n", "~/\n", f"{HOME}\n", f"{HOME}/x\n", "/x\n", "~/x\n", "\n\n/x\n\n", "/x\n/y\n", ""]


def test_the_form_check_takes_a_repository_section_exactly_when_it_holds_a_path():
    assert todo_v3.spec_form_breaks(FORM.format(section=""), "example") == []
    seen = set()
    for section in sections():
        if any(line.startswith("#") for line in section.split("\n")):
            continue
        text = FORM.format(section=f"## Repository\n\n{section}\n" if section.strip() else "## Repository\n\n")
        breaks = todo_v3.spec_form_breaks(text, "example")
        assert (breaks == []) == accepted(section), (section, breaks)
        seen.add(accepted(section))
        for each in breaks:
            assert each.startswith("## Repository ") and each.endswith(todo_v3.REPOSITORY_STEP), each
            assert "\n" not in each and ". " not in each
    assert seen == {True, False}


def test_a_spec_without_the_section_is_still_checked_in_full():
    broken = FORM.format(section="").replace("## Scope\n\nx", "## Scope\n")
    breaks = todo_v3.spec_form_breaks(broken, "example")
    assert breaks and all("## Scope is empty" in each for each in breaks)
    assert todo_v3.spec_form_breaks(FORM.format(section=""), "example") == []
    assert todo_v3.spec_form_breaks(spec_text("example"), "example") == []


def test_an_amendment_to_an_adopted_spec_without_the_section_gets_the_full_form_check(repo):
    import lane_agent
    root = repo.root
    adopted = spec_text("example")
    assert "## Repository" not in adopted and todo_v3.spec_form_breaks(adopted, "example") == []
    path = "docs/specs/example.md"
    amended = adopted.replace("1. The work.", "1. The work, amended.")
    assert lane_agent.amended_text(root, "example", root, path, amended, adopted).startswith("# example")
    broken = amended.replace("## Non-goals\n\n", "")
    with pytest.raises(I.Refused, match="## Non-goals is missing"):
        lane_agent.amended_text(root, "example", root, path, broken, adopted)


def test_a_path_of_another_repository_passes_when_it_is_in_the_form():
    other = "~/somewhere/else"
    text = FORM.format(section=f"## Repository\n\n{other}\n\n")
    assert todo_v3.spec_form_breaks(text, "example") == []
    assert todo_v3.spec_form_breaks(text.replace(other, "/opt/other"), "example") == []
