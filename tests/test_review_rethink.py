"""Guards for docs/specs/review-rethink.md items 1 to 8: no separate review;
the owner's `/inv discussed` prints the check of the Spec and changes nothing,
and the owner's `/inv adopt` is the one event that starts an adoption.

Each test makes its investigations in a temporary repository; the Supervisor's
answer is the engine's, asked with the caller's process id as its socket would
give it, and a request handed to the Supervisor is only recorded.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm")]
sys.path.insert(0, str(ROOT))
from test_inv_toolkit import FIRST, SECOND, ask, investigation, repo, spec_text, status_of  # noqa: E402,F401
from test_pr_landing import commit, write  # noqa: E402
from test_supervisor import engine, session  # noqa: E402,F401
from harness.supervisor import supervisor  # noqa: E402
import investigate as I  # noqa: E402
import investigation_links as links  # noqa: E402
import investigation_states as states  # noqa: E402
import investigation_tools as tools  # noqa: E402
import kept  # noqa: E402
import todo_v3  # noqa: E402


def adoptions(repo):
    return [each for each in repo.told if each["kind"] == "adopt"]


def by_owner(engine, monkeypatch, root, name, *words):
    """`scripts/inv NAME tool WORDS` as the agent runs it for the owner's line."""
    monkeypatch.setattr(supervisor, "rpc", lambda message, timeout: engine.handle(message, 12))
    return I.tool(SimpleNamespace(name=name, words=list(words)), root)


def old_shape(root, name, row, session="one", **extra):
    """An investigation as one started before this work records it, mid-review:
    a review running, `auto`, a `discussed` allowance, a review's history and
    a review message still waiting."""
    directory = investigation(root, name, row, session=session, agent_state="checking", state="checking",
                              bare_pid=999999, bare_group=999999, bare={"state": "running", "attempts": 1},
                              **extra)
    status = status_of(root, name)
    status["inv"] = {"auto": True, "allowances": [{"kind": "discussed"}], "narrow": False}
    (directory / "bare-history.json").write_text(json.dumps([{"run": 1, "findings": ["a hole"], "checked": []}]))
    states.add_message(directory, status, "review", "[review] The review found one thing.")
    (directory / "status.json").write_text(json.dumps(status))
    return directory


def end_messages(root, name):
    data = status_of(root, name)
    for each in data.get("messages", []):
        each["state"] = "ended"
    (root / "_dev/explore" / name / "status.json").write_text(json.dumps(data))


# ---------------------------------------------------------------- items 1 and 2


def test_discussed_prints_the_check_naming_the_spec_and_changes_nothing(engine, repo):
    root = repo.root
    session(engine)
    directory = investigation(root, "alpha", FIRST)
    before = (directory / "status.json").read_bytes()
    answer = ask(engine, root, "alpha", "discussed")
    assert not answer["refused"] and not answer.get("adopt")
    first = answer["text"].split(". ")[0]
    assert "_dev/explore/alpha/alpha.md" in first
    assert answer["text"] == tools.check_text("alpha", "_dev/explore/alpha/alpha.md")
    questions = answer["text"].split("Questions\n\n")[1].split("\n\n")[0].splitlines()
    assert [line.split(":")[0] for line in questions] == ["- Conflict", "- Current", "- Outside"]
    assert questions[1] == ("- Current: Does what the Spec says or takes as given about the implementation "
                            "differ from the implementation as it stands now?")
    for words in ("- Conflict: Does the work, built as written", "- Outside: Does current official documentation",
                  "List, search and read them.", f"`{states.do('alpha')} links`"):
        assert words in answer["text"]
    assert answer["text"].endswith("Tell the owner what you found, also when you found nothing, and stop.")
    assert (directory / "status.json").read_bytes() == before
    assert repo.told == [] and states.current(root, "alpha", status_of(root, "alpha")) == "discussing"


def test_the_review_and_its_commands_are_gone():
    for path in ("harness/barecheck", "scripts/investigation_review.py"):
        assert not (ROOT / path).exists(), path
    models = (ROOT / "harness/config/models.toml").read_text()
    assert "[bare]" not in models
    sys.path.insert(0, str(ROOT / "harness/workers/scripts"))
    import providers
    assert providers.ROLES == ("investigate", "writer", "reviewer")
    # A models.toml that still names the retired role parses.
    assert set(providers.parse_models(models + '\n[bare]\nprovider = "codex"\nmodel = "m"\neffort = "e"\n')) \
        == set(providers.ROLES)
    for mode in ("state", "bare", "report"):
        done = subprocess.run([sys.executable, str(ROOT / "scripts/investigate.py"), mode, "--name", "alpha"],
                              capture_output=True, text=True)
        assert done.returncode != 0 and "invalid choice" in done.stderr, mode
    assert [each[0] for each in states.STATE_MEANINGS] == ["discussing", "adopting", "adopted", "ended"]


# ---------------------------------------------------------------- items 3 and 4


def test_adopt_with_no_review_starts_the_adoption_and_admits_on_the_owners_adopt(engine, repo, monkeypatch):
    root = repo.root
    session(engine)
    directory = investigation(root, "alpha", FIRST)
    assert not (directory / "bare-history.json").exists()
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    answer = by_owner(engine, monkeypatch, root, "alpha", "adopt")
    assert not answer["refused"] and I.ADOPTION_STARTED in answer["text"]
    assert [each["investigation"] for each in adoptions(repo)] == ["alpha"]
    assert status_of(root, "alpha")["agent_state"] == "adopting"
    assert todo_v3.adoption_basis("alpha") == "investigation alpha, adopted on the owner's /inv adopt"
    with pytest.raises(todo_v3.V3Error, match="--investigation NAME"):
        todo_v3.adoption_basis(None)
    assert not hasattr(todo_v3, "require_completed_review") and not hasattr(todo_v3, "review_basis")


@pytest.mark.parametrize("cause", ["form", "news", "waited", "hand-over"])
def test_adopt_is_held_back_with_the_reason_told_and_stays_in_discussing(engine, repo, monkeypatch, cause):
    root = repo.root
    session(engine)
    directory = investigation(root, "alpha", FIRST)
    if cause == "form":
        (directory / "alpha.md").write_text(spec_text("alpha", narrow=True))
        expected = "the Spec breaks the form"
    elif cause == "news":
        investigation(root, "gamma", SECOND, session="two")
        write(root, "_dev/explore/links.json", json.dumps({"links": [{"names": ["alpha", "gamma"], "first": None}]}))
        write(root, "docs/specs/gamma.md", "# gamma\n")
        commit(root, "Land gamma")
        assert links.tell_landed(root, "gamma", "lane-2", "m2", []) == []
        monkeypatch.setattr(states, "ask_to_send", lambda root, name: None)
        expected = "news comes to you first in a message"
    elif cause == "waited":
        investigation(root, "gamma", SECOND, session="two")
        write(root, "_dev/explore/links.json", json.dumps({"links": [{"names": ["alpha", "gamma"],
                                                                      "first": "gamma"}]}))
        expected = "the Spec waits for the linked Specs that land first: docs/specs/gamma.md"
    else:
        def refuse(request):
            raise OSError("the socket is gone")
        monkeypatch.setattr(states, "hand_over", refuse)
        expected = "the adoption request could not be handed over to the Supervisor: the socket is gone"
    before = status_of(root, "alpha")
    answer = by_owner(engine, monkeypatch, root, "alpha", "adopt")
    assert answer["refused"] and expected in answer["text"], answer["text"]
    assert answer["text"].startswith("The owner's `/inv adopt` is held back, and investigation alpha stays in "
                                     "discussing: ")
    assert "Nothing of this `/inv adopt` is kept" in answer["text"]
    after = status_of(root, "alpha")
    assert states.current(root, "alpha", after) == "discussing" and not adoptions(repo)
    assert after["inv"] == before["inv"] == tools.fresh() and "approvals" not in after


def test_the_authority_section_says_the_narrow_path_rests_on_adopt():
    text = (ROOT / "harness/global/CLAUDE.md").read_text()
    assert ("reach main without a lane: the Supervisor lands them, by one PR it merges, at the Spec's adoption on "
            "the owner's `/inv adopt`, before its lane opens") in text
    assert "follows a review" not in text
    generated = (ROOT / "harness/generated/AGENTS.md").read_text()
    assert "at the Spec's adoption on the owner's `/inv adopt`" in generated
    done = subprocess.run([sys.executable, str(ROOT / "scripts/render_harness.py"), "--check"], cwd=ROOT,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


# ---------------------------------------------------------------- item 5


def test_auto_manual_and_the_state_commands_are_gone_and_discussing_marks_only_an_adopted_turn(
        engine, repo, monkeypatch, tmp_path):
    root = repo.root
    session(engine)
    investigation(root, "alpha", FIRST)
    for tool in ("auto", "manual"):
        answer = ask(engine, root, "alpha", tool)
        assert answer["refused"] and answer["text"].startswith(f"Refused: `{tool}` is no tool."), answer["text"]
    for word in ("discussed", "stopped"):
        done = subprocess.run([sys.executable, str(ROOT / "scripts/inv"), "alpha", word], cwd=root,
                              capture_output=True, text=True)
        assert done.returncode == 1 and done.stderr.startswith("ERROR inv refused: "), done.stderr
        assert f"`{word}` is no command any more" in done.stderr
    with pytest.raises(I.Refused, match="`discussing` is taken only in adopted.*alpha is discussing"):
        states.discussing(SimpleNamespace(name="alpha"), root)

    # In adopted, a turn that ends with a question to the owner about a lane item:
    # the kept agent's `discussing` makes the item wait as `asked`.
    data = status_of(root, "alpha")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(dict(data, agent_state="adopted")))
    kept.write(root, {"lane": "lane-1", "investigation": "alpha", "items": {"item-1": {"state": "delivered"}}})
    import lane_agent
    carrier = lane_agent.Carrier(root, "lane-1", "item-1")
    carrier.turns = SimpleNamespace(Turn=lambda herdr, delivered: None)
    monkeypatch.setattr(carrier, "queue_item", lambda: {"id": "item-1", "status": "pending"})
    assert states.discussing(SimpleNamespace(name="alpha"), root) == {"state": "adopted", "escalations": 1}
    carrier.turn_ended({}, {"id": "item-1"}, "delivered", False)
    assert kept.load(root, "lane-1")["items"]["item-1"]["state"] == "asked"


# ---------------------------------------------------------------- item 6


def test_a_landing_after_a_held_adopt_gives_no_allowance_and_the_next_adopt_starts(engine, repo, monkeypatch):
    root = repo.root
    session(engine)
    investigation(root, "alpha", FIRST)
    investigation(root, "gamma", SECOND, session="two")
    write(root, "_dev/explore/links.json", json.dumps({"links": [{"names": ["alpha", "gamma"], "first": "gamma"}]}))
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    held = by_owner(engine, monkeypatch, root, "alpha", "adopt")
    assert held["refused"] and "docs/specs/gamma.md" in held["text"] and not adoptions(repo)

    write(root, "docs/specs/gamma.md", "# gamma\n")
    commit(root, "Land gamma")
    assert links.tell_landed(root, "gamma", "lane-2", "m2", []) == []
    after = status_of(root, "alpha")
    # Nothing started: no adoption, no review, no allowance.
    assert not adoptions(repo) and after["inv"] == tools.fresh() and states.current(root, "alpha", after) == "discussing"
    assert [each["kind"] for each in after["messages"]] == ["landing"]
    assert not (root / "_dev/explore/alpha/bare-history.json").exists() and "bare" not in after
    end_messages(root, "alpha")
    started = by_owner(engine, monkeypatch, root, "alpha", "adopt")
    assert not started["refused"] and [each["investigation"] for each in adoptions(repo)] == ["alpha"]


# ---------------------------------------------------------------- item 7 (states)


def test_a_refused_adoption_returns_to_discussing_and_a_dropped_row_ends(engine, repo, monkeypatch):
    root = repo.root
    session(engine)
    investigation(root, "alpha", FIRST, agent_state="adopting")
    assert states.current(root, "alpha", status_of(root, "alpha")) == "adopting"
    assert states.refused(root, "alpha", "the leak scan failed.")
    status = status_of(root, "alpha")
    assert states.current(root, "alpha", status) == "discussing"
    [message] = [each for each in status["messages"] if each["kind"] == "refused"]
    text = Path(message["file"]).read_text()
    assert text.startswith("[adoption] The adoption was refused: the leak scan failed.\n")
    assert "`/inv adopt`" in text
    end_messages(root, "alpha")
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    assert not by_owner(engine, monkeypatch, root, "alpha", "adopt")["refused"]
    assert status_of(root, "alpha")["agent_state"] == "adopting"

    investigation(root, "beta", SECOND, session="two")
    assert states.current(root, "beta", status_of(root, "beta")) == "discussing"
    write(root, "docs/rows/20260102-000002.json", json.dumps(dict(
        id=SECOND, spec=None, status="dropped", depends_on=[], reason="Given up.", summary="The second matter.",
        summary_date="2026-01-02")))
    commit(root, "Drop the second")
    assert states.current(root, "beta", status_of(root, "beta")) == "ended"


# ---------------------------------------------------------------- item 8


def test_an_investigation_from_before_this_work_is_discussing_prints_the_check_and_is_adopted(
        engine, repo, monkeypatch):
    root = repo.root
    session(engine)
    old_shape(root, "alpha", FIRST)
    status = status_of(root, "alpha")
    assert states.current(root, "alpha", status) == "discussing"
    assert states.pending_messages(status) == [] and not states.needs_watch(root, "alpha", status)
    answer = ask(engine, root, "alpha", "discussed")
    assert not answer["refused"] and answer["text"] == tools.check_text("alpha", "_dev/explore/alpha/alpha.md")
    assert status_of(root, "alpha") == status
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    assert not by_owner(engine, monkeypatch, root, "alpha", "adopt")["refused"]
    assert states.current(root, "alpha", status_of(root, "alpha")) == "adopting"
    assert [each["investigation"] for each in adoptions(repo)] == ["alpha"]


def test_an_adoption_begun_before_this_work_goes_on_to_its_admission(engine, repo, monkeypatch):
    """The adoption of review-rethink itself: begun under the review, its
    status.json in the old shape, it goes on through the Supervisor's steps
    (adopt.py check, worktree, admit and contract) with no review."""
    import adopt
    root = repo.root
    old_shape(root, "alpha", FIRST)
    data = status_of(root, "alpha")
    data.update(agent_state="adopting", state="completed", approvals=1,
                bare={"state": "completed", "findings": [], "attempts": 1})
    data["inv"]["allowances"] = []
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    (root / "docs/decisions/units").mkdir(parents=True)
    (root / "docs/decisions/units/d-ah-20260101-000000.md").write_text("# d-ah-20260101-000000\n")
    commit(root, "First decision")
    assert states.current(root, "alpha", status_of(root, "alpha")) == "adopting"

    adopt.check(root, "alpha")
    adopt.make_worktree(root, "alpha")
    worktree = I.worktree_of(status_of(root, "alpha"))
    assert (worktree / "docs/specs/alpha.md").read_text().startswith("# alpha\n")
    from harness.supervisor import supervisor as S
    monkeypatch.setattr(S, "caller_identity", lambda: {"session": "main-of-alpha", "runtime": "claude"})
    row = todo_v3.admit(worktree, "docs/specs/alpha.md", why="adopted", investigation="alpha", idea_row=FIRST)
    assert row["id"] == FIRST and row["status"] == "open"
    [unit] = [json.loads(each.read_text()) for each in (worktree / "docs/decisions/units").glob("*.json")]
    assert "Adopt docs/specs/alpha.md as the implementation authority" in json.dumps(unit)
    assert "basis=investigation alpha, adopted on the owner's /inv adopt;" in json.dumps(unit, ensure_ascii=False)
    assert adopt.contract(root, "alpha")["row"] == FIRST


# ---------------------------------------------------------------- item 6


def test_the_texts_tell_of_four_states_and_the_owners_adopt_and_not_of_a_review():
    readme = (ROOT / "README.md").read_text()
    for state, meaning, actor, end in states.STATE_MEANINGS:
        assert f"| `{state}` | {meaning} | {actor} | {end} |" in readme
    assert "| `discussed` |" not in readme and "`bare` (the investigation's" not in readme
    inv = (ROOT / "skills/inv/SKILL.md").read_text()
    assert "`[adoption] `" in inv and "`[review] `" not in inv
    skill = (ROOT / "skills/investigate/SKILL.md").read_text()
    assert "the owner's `/inv adopt` there is the one event that starts the adoption" in skill
    for gone in ("investigate.py report", "/inv auto", "`discussed` allowance", "`discussed`, `adopting`"):
        assert gone not in skill, gone
    role = " ".join(I.ROLE.split())
    assert "the owner's `/inv adopt` starts the adoption" in role and "/inv auto" not in role
    listing = tools.listing()
    assert "- adopt" in listing and "auto" not in listing and "manual" not in listing
