"""Guards for the owner's tools of an investigate agent (docs/specs/inv-toolkit.md items 1 to 10).

Each test makes its investigations in a temporary repository; the Supervisor's
answer is the engine's, asked with the caller's process id as its socket would
give it.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/barecheck/scripts", "tests", "harness/farm")]
from git_fixtures import configure, reached_without_mark  # noqa: E402
from test_pr_landing import commit, git, write  # noqa: E402
from test_supervisor import engine, session  # noqa: E402,F401
import investigate as I  # noqa: E402
import investigation_links as links  # noqa: E402
import investigation_merge  # noqa: E402
import investigation_send  # noqa: E402
import investigation_states as states  # noqa: E402
import investigation_tools as tools  # noqa: E402
import records  # noqa: E402
import todo_v3  # noqa: E402

ROWS = {"t-ah-20260101-000001": "The first matter.", "t-ah-20260101-000002": "The second matter.",
        "t-ah-20260101-000003": "A third matter.", "t-ah-20260101-000004": "A later matter of the second."}
FIRST, SECOND, THIRD, FOLLOW = ROWS
PREFIX = re.compile(r"\A\[[^\]\n]+\] ")


def spec_text(name, narrow=False):
    narrow_path = "## Narrow path\n\n" if narrow else ""
    return (f"# {name}\n\n## Aim\n\nThe aim.\n\n## Scope\n\n1. The work.\n\n## Verification\n\n"
            f"- Test: the work holds.\n\n## Preconditions\n\n{narrow_path}## Constraints\n\n## Non-goals\n\n"
            "## Follow-ups\n")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Inv Toolkit Test")
    git(root, "config", "user.email", "inv@example.invalid")
    write(root, ".gitignore", "/_dev/\n")
    configure(root)
    for number, (row, text) in enumerate(ROWS.items(), 1):
        write(root, f"docs/rows/20260101-00000{number}.json", json.dumps(dict(
            id=row, spec=None, status="idea", depends_on=[], reason="", summary=text, summary_date="2026-01-01")))
    commit(root)
    told = []
    monkeypatch.setattr(states, "hand_over", lambda request: told.append(request) or "request")
    monkeypatch.setattr(states, "supervisor_rows", lambda: ([], []))
    root = root.resolve()
    return SimpleNamespace(root=root, told=told)


def investigation(root, name, row, *, session="one", inv=True, agent_state="escalation", narrow=False, **extra):
    directory = root / "_dev/explore" / name
    (directory / "herdr").mkdir(parents=True)
    (directory / f"{name}.md").write_text(spec_text(name, narrow), encoding="utf-8")
    ledger = directory / "herdr/ledger.json"
    ledger.write_text(json.dumps({"run_id": f"run-{name}", "created": [{
        "attempt_id": f"attempt-{name}", "name": name, "kind": "claude", "pane_id": f"pane-{name}",
        "agent_session": {"agent": "claude", "kind": "id", "source": "herdr:claude", "value": session}}]}))
    states_of_row = records.row_states(root).get(row) or [[None]]
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": f"_dev/explore/{name}/{name}.md",
              "started_at": "2026-01-02T00:00:00+00:00", "idea_row": row, "row_state": states_of_row[-1][0],
              "session": f"main-of-{name}", "runtime": "claude", "agent_state": agent_state,
              "herdr": {"ledger": str(ledger), "attempt_id": f"attempt-{name}", "report": str(directory / "report.md")},
              **extra}
    if inv:
        status["inv"] = tools.fresh()
    (directory / "status.json").write_text(json.dumps(status))
    return directory


def status_of(root, name):
    return json.loads((root / "_dev/explore" / name / "status.json").read_text())


def ask(e, root, name, *words, pid=12):
    return e.handle(dict(op="inv_tool", repository=str(root), investigation=name, words=list(words)), pid)


# ---------------------------------------------------------------- item 1


def test_the_skill_runs_only_on_the_owners_word_in_both_runtimes():
    text = (ROOT / "skills/inv/SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    assert front["name"] == "inv" and front["disable-model-invocation"] is True
    assert "\n" not in front["description"]
    policy = yaml.safe_load((ROOT / "skills/inv/agents/openai.yaml").read_text())["policy"]
    assert policy["allow_implicit_invocation"] is False
    registry = (ROOT / "registry.toml").read_text()
    assert '[skills.inv]\nsource = "skills/inv"\nenabled = true' in registry
    for argv in (["scripts/non_grill_inventory.py"], ["scripts/skill_shape/shape_gate.py", "skills/inv"],
                 ["scripts/skill_shape/shape_gate.py", "skills/investigate"]):
        done = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True)
        assert done.returncode == 0, done.stdout + done.stderr
    ownership = json.loads((ROOT / "skills/inv/scripts/script_ownership.json").read_text())
    assert ownership["status"] == "reviewed-clear"
    assert ownership["reviewed_sha256"] == hashlib.sha256((ROOT / "skills/inv/SKILL.md").read_bytes()).hexdigest()
    assert {"tool", "merge", "send"} <= set(re.search(r'MODES = \(([^)]*)\)', (ROOT / "scripts/inv").read_text(),
                                                      re.S).group(1).replace('"', " ").split())


def test_every_text_the_harness_types_into_an_agents_tab_begins_with_a_bracketed_prefix(repo, monkeypatch):
    root = repo.root
    investigation(root, "alpha", FIRST)
    status = status_of(root, "alpha")
    message = dict(failed=False, reasons=[], sentences=[], blocked=None, news=False, spec_sha256="x")
    texts = [
        states.review_message(root, "alpha", status["spec"], dict(message, failed=True, reasons=["gone"]), False),
        states.review_message(root, "alpha", status["spec"], dict(message, sentences=["one"]), True),
        states.review_message(root, "alpha", status["spec"], message, True),
        states.review_message(root, "alpha", status["spec"], message, False, status),
        states.review_message(root, "alpha", status["spec"], dict(message, blocked="held"), False, status),
        states.row_message(root, "alpha", FIRST, "more", []),
        links.link_message("alpha", "beta"),
        links.landing_message(root, "alpha", "beta", "abc"),
        investigation_send.prefixed("alpha", "hello"),
    ]
    sent = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: sent.append(argv) or SimpleNamespace(
        returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(I, "bind_session", lambda *a, **k: None)
    I.tell(SimpleNamespace(name="alpha", text="hi"), root)
    texts.append(sent[-1][sent[-1].index("--text") + 1])
    directory = root / "_dev/explore/alpha"
    with I.investigation_lock.locked(directory):
        states.end_go_ahead(directory, "alpha", status)
    assert states.refused(root, "alpha", "a cause")
    for kept in status_of(root, "alpha")["messages"] + status["messages"]:
        texts.append(Path(kept["file"]).read_text())
    import kept as kept_items
    texts.append(kept_items.message(root, {"lane": "l", "investigation": "alpha"}, {"decision": "decide"}))
    assert all(PREFIX.match(text) for text in texts), [t for t in texts if not PREFIX.match(t)]


# ---------------------------------------------------------------- items 2 to 4


def test_the_supervisor_answers_records_and_refuses_each_tool(engine, repo):
    root = repo.root
    session(engine)  # claude:one at pid 10; the caller is its child, pid 12.
    investigation(root, "alpha", FIRST)
    investigation(root, "beta", SECOND, session="two")

    listed = ask(engine, root, "alpha")
    assert not listed["refused"] and "/inv TOOL" in listed["text"] and tools.MANUAL_NOW in listed["text"]
    for tool in tools.TOOLS:
        assert f"- {tool}" in listed["text"]

    answer = ask(engine, root, "alpha", "auto")
    assert answer["text"] == tools.auto_text("alpha") and status_of(root, "alpha")["inv"]["auto"] is True
    refused = ask(engine, root, "alpha", "nonsense")
    assert refused["refused"] and refused["text"].endswith(tools.auto_text("alpha"))  # Given back while automatic.
    answer = ask(engine, root, "alpha", "manual")
    assert not answer["refused"] and status_of(root, "alpha")["inv"]["auto"] is False
    assert "`/inv discussed`" in answer["text"] and answer["text"].endswith(tools.MANUAL_NOW)

    for words in (["discussed"], ["discussed"], ["split", "gamma"], ["merge", "beta"], ["send", "main"],
                  ["send", "beta"], ["send", "beta"], ["narrow"]):
        answer = ask(engine, root, "alpha", *words)
        assert not answer["refused"], answer["text"]
    record = status_of(root, "alpha")["inv"]
    assert record["allowances"] == [{"kind": "discussed"}, {"kind": "split", "new": "gamma"},
                                    {"kind": "merge", "other": "beta"}, {"kind": "send", "target": "main"},
                                    {"kind": "send", "target": "beta"}]
    assert record["narrow"] is True
    assert "discussed` now" in ask(engine, root, "alpha", "discussed")["text"]
    assert "spin-off --new gamma" in ask(engine, root, "alpha", "split", "gamma")["text"]
    assert "merge --with beta" in ask(engine, root, "alpha", "merge", "beta")["text"]
    assert "send --to main --text TEXT" in ask(engine, root, "alpha", "send", "main")["text"]
    assert "### N" not in ask(engine, root, "alpha", "narrow")["text"]
    assert "_dev/explore/alpha/" in ask(engine, root, "alpha", "narrow")["text"]

    for words in (["split"], ["merge", "alpha"], ["send", "lane", "absent"], ["send", "nobody"], ["send", "lane"],
                  ["auto", "now"]):
        answer = ask(engine, root, "alpha", *words)
        assert answer["refused"] and tools.MANUAL_NOW in answer["text"], words
    assert status_of(root, "alpha")["inv"] == record

    # Taken in discussing and discussed; `send` and `split` until the investigation ends.
    data = status_of(root, "alpha")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(dict(data, agent_state="adopted")))
    assert ask(engine, root, "alpha", "discussed")["refused"]
    assert ask(engine, root, "alpha", "auto")["refused"]
    assert not ask(engine, root, "alpha", "split", "delta")["refused"]
    assert not ask(engine, root, "alpha", "send", "main")["refused"]
    data = status_of(root, "alpha")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(dict(data, agent_state="ended")))
    assert ask(engine, root, "alpha", "send", "main")["refused"]
    assert ask(engine, root, "alpha", "split", "epsilon")["refused"]


def test_only_the_agents_session_is_answered_also_after_it_moved(engine, repo):
    root = repo.root
    engine.test_table.update({30: dict(pid=30, parent=1, start="runtime-3", name="claude"),
                              31: dict(pid=31, parent=30, start="shell-3", name="python"),
                              40: dict(pid=40, parent=1, start="runtime-4", name="claude"),
                              41: dict(pid=41, parent=40, start="shell-4", name="python")})
    session(engine)  # claude:one at pid 10.
    investigation(root, "alpha", FIRST)
    investigation(root, "beta", SECOND, session="two")
    engine.register(dict(runtime="claude", session_id="two"), 30)

    # Another investigation's agent is refused.
    other = ask(engine, root, "alpha", "auto", pid=31)
    assert other["refused"] and "claude:two is not the agent's session" in other["text"]
    assert status_of(root, "alpha")["inv"]["auto"] is False

    # The process that held the agent's session moved to another one within it (/clear).
    engine.register(dict(runtime="claude", session_id="cleared"), 10)
    assert not ask(engine, root, "alpha", "auto", pid=12)["refused"]

    # The agent's session in another process, as after /resume moved it to the background.
    engine.register(dict(runtime="claude", session_id="one"), 40)
    assert not ask(engine, root, "alpha", "manual", pid=41)["refused"]
    # The session the tab's process holds now is no longer reached from the agent's.
    refused = ask(engine, root, "alpha", "auto", pid=12)
    assert refused["refused"] and "claude:cleared is not the agent's session" in refused["text"]
    assert status_of(root, "alpha")["inv"]["auto"] is False

    # Nothing is answered for a caller the Supervisor cannot tell.
    assert ask(engine, root, "alpha", "auto", pid=999)["refused"]


def test_an_investigation_started_before_this_work_records_nothing_and_has_no_gate(engine, repo, monkeypatch):
    root = repo.root
    session(engine)
    investigation(root, "old", FIRST, inv=False)
    answer = ask(engine, root, "old", "auto")
    assert answer["refused"] and "started before" in answer["text"]
    assert "inv" not in status_of(root, "old")
    monkeypatch.setattr(states, "start_review", lambda root, directory, name, status: status.update(state="checking"))
    result = states.state(SimpleNamespace(name="old", state="discussed"), root)
    assert result["state"] == "checking"  # No allowance was asked for.
    assert states.form_breaks(root, "old", status_of(root, "old"), spec_text("old", narrow=True).encode()) == []


def test_a_new_investigation_starts_with_reviews_not_automatic(repo, monkeypatch):
    root = repo.root
    monkeypatch.setattr(I, "herdr_call", lambda script, argv, cwd: {"tab_id": "t", "pane_id": "p",
                                                                    "attempt_id": "a"})
    monkeypatch.setattr(I, "bind_session", lambda *a, **k: None)
    I.launch(root, "fresh", FIRST, "understanding", [], {"provider": "claude", "model": "m", "effort": "high"},
             {"session": "main", "runtime": "claude"})
    assert status_of(root, "fresh")["inv"] == {"auto": False, "allowances": [], "narrow": False}
    assert "## Narrow path" not in (root / "_dev/explore/fresh/fresh.md").read_text()
    brief = (root / "_dev/explore/fresh/brief.md").read_text()
    assert "only on the owner's `/inv discussed` or `/inv auto`" in brief
    assert "by yourself when, rereading" not in brief


# ---------------------------------------------------------------- item 5


def test_discussed_is_refused_then_accepted_once_and_reviews_go_on_while_automatic(repo, monkeypatch):
    root = repo.root
    investigation(root, "alpha", FIRST)
    started = []

    def start_review(root, directory, name, status):
        started.append(name)
        status.update(state="checking", bare_pid=None)

    monkeypatch.setattr(states, "start_review", start_review)
    args = SimpleNamespace(name="alpha", state="discussed")
    with pytest.raises(I.Refused, match="/inv discussed"):
        states.state(args, root)
    assert started == []

    def allow(*kinds):
        data = status_of(root, "alpha")
        for kind in kinds:
            tools.add(data, kind)
        data["agent_state"] = "escalation"
        (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))

    allow("discussed")
    assert states.state(args, root)["state"] == "checking" and started == ["alpha"]
    assert status_of(root, "alpha")["inv"]["allowances"] == []
    allow()
    with pytest.raises(I.Refused, match="/inv discussed"):
        states.state(args, root)
    # `discussing` stays free.
    assert states.state(SimpleNamespace(name="alpha", state="discussing"), root)["state"] == "escalation"

    # The adoption of a Spec the last completed review found nothing in waits for the owner's word too.
    data = status_of(root, "alpha")
    content = states.review_text(root, "alpha", data)
    (root / "_dev/explore/alpha/bare-history.json").write_text(json.dumps(
        [{"run": 1, "findings": [], "checked": [], "spec_sha256": hashlib.sha256(content).hexdigest()}]))
    with pytest.raises(I.Refused, match="/inv discussed"):
        states.state(args, root)
    allow("discussed")
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt"})
    assert states.state(args, root)["state"] == "adopting"
    assert status_of(root, "alpha")["inv"]["allowances"] == []

    # While reviews are automatic, no allowance is needed nor used.
    investigation(root, "beta", SECOND)
    data = status_of(root, "beta")
    data["inv"]["auto"] = True
    (root / "_dev/explore/beta/status.json").write_text(json.dumps(data))
    assert states.state(SimpleNamespace(name="beta", state="discussed"), root)["state"] == "checking"


def test_bare_by_hand_is_refused_the_same_way_and_uses_the_same_allowance(repo, monkeypatch):
    root = repo.root
    investigation(root, "alpha", FIRST)
    data = status_of(root, "alpha")
    del data["herdr"]
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    monkeypatch.setattr(I, "bare_check", lambda directory, spec, content: (
        {"state": "failed", "failed": ["stand-in"], "attempts": 0}, []))
    with pytest.raises(I.Refused, match="/inv discussed"):
        I.bare(SimpleNamespace(name="alpha"), root)
    data = status_of(root, "alpha")
    tools.add(data, "discussed")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    I.bare(SimpleNamespace(name="alpha"), root)
    assert status_of(root, "alpha")["inv"]["allowances"] == []
    data = status_of(root, "alpha")
    data.update(state="idle", bare_pid=None, bare_group=None)
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    with pytest.raises(I.Refused, match="/inv discussed"):
        I.bare(SimpleNamespace(name="alpha"), root)


def test_spin_off_merge_and_send_are_refused_without_the_owners_line(repo, monkeypatch, tmp_path):
    root = repo.root
    investigation(root, "alpha", FIRST)
    investigation(root, "beta", SECOND, session="two")
    monkeypatch.setattr(I, "starting_checks", lambda root: {"provider": "claude", "model": "m", "effort": "high"})
    monkeypatch.setattr(I, "free_name", lambda root, name: None)
    monkeypatch.setattr(I, "idea_of", lambda root, row: ({}, "state"))
    launched = []
    monkeypatch.setattr(I, "launch", lambda *args, **kwargs: launched.append(args[1]) or {"name": args[1]})
    understanding = tmp_path / "understanding.md"
    understanding.write_text("The owner's words.")
    spin = SimpleNamespace(name="alpha", new="gamma", understanding=understanding, words="split it",
                           idea_row=THIRD, summary=None)
    with pytest.raises(I.Refused, match="/inv split gamma"):
        I.spin_off(spin, root)
    with pytest.raises(I.Refused, match="/inv merge beta"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="beta"), root)
    with pytest.raises(I.Refused, match="/inv send main"):
        investigation_send.send(SimpleNamespace(name="alpha", to=["main"], text="hello"), root)
    assert launched == [] and repo.told == []

    data = status_of(root, "alpha")
    for kind, value in (("split", "gamma"), ("merge", "beta"), ("send", "main")):
        tools.add(data, kind, value)
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    I.spin_off(spin, root)
    investigation_merge.merge(SimpleNamespace(name="alpha", other="beta"), root)
    investigation_send.send(SimpleNamespace(name="alpha", to=["main"], text="hello"), root)
    assert launched == ["gamma"]
    assert [r["kind"] for r in repo.told] == ["inv-merge", "notice"]
    assert repo.told[1]["text"] == "[investigation alpha] hello" and repo.told[1]["session"] == "main-of-alpha"
    assert status_of(root, "alpha")["inv"]["allowances"] == []
    with pytest.raises(I.Refused, match="/inv split gamma"):
        I.spin_off(spin, root)
    with pytest.raises(I.Refused, match="/inv merge beta"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="beta"), root)
    with pytest.raises(I.Refused, match="/inv send main"):
        investigation_send.send(SimpleNamespace(name="alpha", to=["main"], text="again"), root)


# ---------------------------------------------------------------- item 6


def test_texts_that_name_discussed_say_the_owners_line_unless_reviews_are_automatic(repo):
    root = repo.root
    investigation(root, "alpha", FIRST)
    status = status_of(root, "alpha")
    message = dict(failed=True, reasons=["gone"], sentences=[], blocked=None, news=False, spec_sha256="x")
    manual = states.review_message(root, "alpha", status["spec"], message, False, status)
    assert "once the cause is dealt with, tell the owner; the owner's `/inv discussed`" in manual.replace(
        "Once", "once")
    assert "Run `" not in manual
    status["inv"]["auto"] = True
    automatic = states.review_message(root, "alpha", status["spec"], message, False, status)
    assert automatic.endswith(f"Run `{states.do('alpha')} discussed` once the cause is dealt with.")
    meanings = dict((state, (actor, end)) for state, _, actor, end in states.STATE_MEANINGS)
    assert "/inv discussed" in meanings["discussing"][0] and "/inv discussed" in meanings["discussing"][1]
    readme = (ROOT / "README.md").read_text()
    state, meaning, actor, end = states.STATE_MEANINGS[0]
    assert f"| `{state}` | {meaning} | {actor} | {end} |" in readme
    skill = (ROOT / "skills/investigate/SKILL.md").read_text()
    assert "a main session runs `discussing` or `discussed` only on the owner's word" not in skill
    assert "`discussed` and `spin-off` run only after the owner's `/inv` line" in skill


# ---------------------------------------------------------------- items 9 and 10


def test_narrow_path_is_optional_and_held_only_on_the_owners_word(repo):
    root = repo.root
    assert todo_v3.spec_form_breaks(spec_text("alpha"), "alpha") == []
    assert todo_v3.spec_form_breaks(spec_text("alpha", narrow=True), "alpha") == []
    assert todo_v3.narrow_path(spec_text("alpha")) == []
    assert "## Narrow path" not in (ROOT / "scripts/investigation-spec.md").read_text()
    investigation(root, "alpha", FIRST)
    status = status_of(root, "alpha")
    assert states.form_breaks(root, "alpha", status, spec_text("alpha").encode()) == []
    breaks = states.form_breaks(root, "alpha", status, spec_text("alpha", narrow=True).encode())
    assert len(breaks) == 1 and "`/inv narrow`" in breaks[0]
    status["inv"]["narrow"] = True
    assert states.form_breaks(root, "alpha", status, spec_text("alpha", narrow=True).encode()) == []
    assert states.form_breaks(root, "alpha", status, spec_text("alpha").encode()) == []


# ---------------------------------------------------------------- item 7


def test_a_merge_copies_merges_the_rows_moves_follow_ups_and_links_and_ends_the_other(repo, monkeypatch):
    root = repo.root
    alpha = investigation(root, "alpha", FIRST)
    beta = investigation(root, "beta", SECOND, session="two", follow_ups=[{"id": FOLLOW, "text": "later"}])
    investigation(root, "gamma", THIRD, session="three")
    investigation(root, "delta", "t-ah-20260101-000009", session="four")
    (beta / "brief.md").write_text("beta's brief")
    (beta / "references").mkdir()
    (beta / "references/shot.png").write_bytes(b"png")
    write(root, "_dev/explore/links.json", json.dumps({"links": [
        {"names": ["alpha", "beta"], "first": None}, {"names": ["beta", "gamma"], "first": "beta"},
        {"names": ["beta", "delta"], "first": None}, {"names": ["alpha", "delta"], "first": "alpha"}]}))
    # Refusals: the same investigation, and a third holding one of the rows.
    with pytest.raises(I.Refused, match="not merged into itself"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="alpha"), root)
    investigation(root, "holder", SECOND, session="five")
    with pytest.raises(I.Refused, match="investigation holder"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="beta"), root)
    import shutil
    shutil.rmtree(root / "_dev/explore/holder")

    result = investigation_merge.merge_step(SimpleNamespace(name="alpha", other="beta"), root)
    assert result["failed"] is None, result
    assert not beta.exists()
    copied = alpha / "merged/beta"
    assert (copied / "beta.md").read_text() == spec_text("beta") and (copied / "brief.md").read_text() == "beta's brief"
    assert (copied / "references/shot.png").read_bytes() == b"png"

    status = status_of(root, "alpha")
    rows = {row["id"]: row for row in records.current_rows(root)}
    new = rows[status["idea_row"]]
    assert new["merged_from"] == [FIRST, SECOND] and new["depends_on"] == [] and new["status"] == "idea"
    assert all(rows[old]["status"] == "dropped" and rows[old]["reason"] == f"Merged into {new['id']}"
               for old in (FIRST, SECOND))
    assert status["row_state"] == records.row_states(root)[new["id"]][-1][0]
    assert states.row_gain(root, status) is None  # What the agent knows is read against the new row.
    assert states.current(root, "alpha", status) == "escalation"

    assert status["follow_ups"] == [{"id": FOLLOW, "text": "later"}]
    assert f"- {FOLLOW}: later" in (alpha / "alpha.md").read_text()
    assert states.hand_written_follow_ups("alpha", status, (alpha / "alpha.md").read_text()) == []
    assert "Investigation beta was merged into investigation alpha" in todo_v3.idea_text(rows[FOLLOW])[1]

    assert sorted((sorted(link["names"]), link["first"]) for link in links.read(root)) == [
        (["alpha", "delta"], "alpha"), (["alpha", "gamma"], "alpha")]
    for third in ("gamma", "delta"):
        told = [m for m in status_of(root, third).get("messages", []) if m["kind"] == "merge"]
        assert len(told) == 1 and Path(told[0]["file"]).read_text().startswith("[merge] Investigation beta")

    report = [m for m in status["messages"] if m["kind"] == "merge"]
    text = Path(report[0]["file"]).read_text()
    assert text.startswith("[merge] Investigation beta was merged into yours.")
    assert "The second matter." in text and "merged/beta" in text
    notices = [r for r in repo.told if r["kind"] == "notice"]
    assert notices and notices[0]["session"] == "main-of-beta" and "merged into investigation alpha" in notices[0]["text"]


def test_a_merge_of_investigations_sharing_a_row_or_out_of_discussing_is_refused(repo):
    root = repo.root
    investigation(root, "alpha", FIRST)
    investigation(root, "beta", FIRST, session="two")
    investigation(root, "gamma", SECOND, session="three", agent_state="adopted")
    data = status_of(root, "alpha")
    tools.add(data, "merge", "beta")
    tools.add(data, "merge", "gamma")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    with pytest.raises(I.Refused, match="share an idea row"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="beta"), root)
    with pytest.raises(I.Refused, match="discussing or discussed"):
        investigation_merge.merge(SimpleNamespace(name="alpha", other="gamma"), root)
    assert len(status_of(root, "alpha")["inv"]["allowances"]) == 2


# ---------------------------------------------------------------- item 8


def test_send_to_another_investigation_is_a_kept_message_and_a_second_is_refused(repo):
    root = repo.root
    investigation(root, "alpha", FIRST)
    investigation(root, "beta", SECOND, session="two")
    data = status_of(root, "alpha")
    tools.add(data, "send", "beta")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    investigation_send.send(SimpleNamespace(name="alpha", to=["beta"], text="Read my Scope item 3."), root)
    kept = status_of(root, "beta")["messages"]
    assert [(m["kind"], m["from"], m["state"]) for m in kept] == [("investigation", "alpha", "waiting")]
    assert Path(kept[0]["file"]).read_text() == "[investigation alpha] Read my Scope item 3.\n"
    assert repo.told[-1] == states.watch_request(root, "beta")
    with pytest.raises(I.Refused, match="/inv send beta"):
        investigation_send.send(SimpleNamespace(name="alpha", to=["beta"], text="again"), root)


FAKE_HERDR = """#!/usr/bin/env python3
import json, os, sys
log = os.environ["FAKE_HERDR_LOG"]
shown = json.load(open(os.environ["FAKE_HERDR_SHOWN"]))
args = sys.argv[1:]
with open(log, "a") as stream:
    stream.write(json.dumps(args) + "\\n")
if args[:2] == ["agent", "get"]:
    status = shown.get(args[2], "idle")
    print(json.dumps({"result": {"agent": {"agent_status": status, "state_change_seq": 1, "pane_id": args[2],
                                           "agent": "claude"}}}))
elif args[:2] == ["agent", "wait"]:
    print(json.dumps({"result": {"agent": {"agent_status": "working", "state_change_seq": 2}}}))
else:
    print(json.dumps({"result": {}}))
"""


def lane_round(root, tmp_path, lane, shown):
    """A round of LANE that waits for three workers herdr shows as SHOWN."""
    rounds = tmp_path / "rounds" / lane
    run = rounds / "round-1"
    run.mkdir(parents=True)
    created = []
    for number, status in enumerate(shown, 1):
        report = run / f"w{number}/report.md"
        report.parent.mkdir()
        created.append({"attempt_id": f"a{number}", "name": f"w{number}", "role": "writer" if number == 1 else
                        "reviewer", "kind": "claude", "pane_id": f"p{number}", "report": str(report),
                        "spawn_state": "running", "lane": {"name": lane, "repo": str(root)}})
    (run / "ledger.json").write_text(json.dumps({"run_id": "run-lane", "created": created}))
    (rounds / "round-1.json").write_text(json.dumps({"round": 1, "paths": {"directory": str(run)}}))
    holder = subprocess.Popen([sys.executable, "-c", (
        "import fcntl, sys, time\n"
        f"f = open({str(rounds / 'round.lock')!r}, 'a'); fcntl.flock(f, fcntl.LOCK_EX)\n"
        "print('held', flush=True); time.sleep(600)")], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "held"
    index = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "herdr-ops/lane-runs"
    index.mkdir(parents=True, exist_ok=True)
    (index / f"{lane}.txt").write_text(str(run / "ledger.json") + "\n")
    herdr = tmp_path / "herdr"
    herdr.write_text(FAKE_HERDR)
    herdr.chmod(0o755)
    return holder, herdr


def test_send_to_a_lane_reaches_only_the_worker_herdr_shows_working(repo, tmp_path, monkeypatch):
    root = repo.root
    lane = "lane-1"
    write(root, "docs/lanes/opened/lane-1.json", json.dumps({"lane": lane, "row_id": THIRD, "worktree": str(
        tmp_path / "lane"), "opened_at": "2026-01-01T00:00:00+00:00"}))
    commit(root)
    investigation(root, "alpha", FIRST)
    data = status_of(root, "alpha")
    tools.add(data, "send", f"lane {lane}")
    (root / "_dev/explore/alpha/status.json").write_text(json.dumps(data))
    shown = tmp_path / "shown.json"
    holder, herdr = lane_round(root, tmp_path, lane, ["working", "idle", "blocked"])
    try:
        log = tmp_path / "herdr.log"
        monkeypatch.setenv("HERDR_BIN_PATH", str(herdr))
        monkeypatch.setenv("FAKE_HERDR_LOG", str(log))
        monkeypatch.setenv("FAKE_HERDR_SHOWN", str(shown))
        monkeypatch.setenv("HERDR_ENV", "1")
        sys.path.append(str(I.HERDR_OPS))
        import _common
        monkeypatch.setattr(_common, "HERDR_BIN", str(herdr))

        # A lane with no worker shown working is refused, and the allowance stays.
        shown.write_text(json.dumps({"p1": "idle", "p2": "idle", "p3": "blocked"}))
        with pytest.raises(I.Refused, match="no worker"):
            investigation_send.send(SimpleNamespace(name="alpha", to=["lane", lane], text="Note this."), root)
        assert status_of(root, "alpha")["inv"]["allowances"] == [{"kind": "send", "target": f"lane {lane}"}]

        shown.write_text(json.dumps({"p1": "working", "p2": "idle", "p3": "blocked"}))
        investigation_send.send(SimpleNamespace(name="alpha", to=["lane", lane], text="Note this."), root)
        request = repo.told[-1]
        assert request["kind"] == "inv-send" and request["lane"] == lane
        assert status_of(root, "alpha")["inv"]["allowances"] == []
        result = investigation_send.lane_send(SimpleNamespace(name="alpha", lane=lane,
                                                              text_file=request["file"]), root)
        assert result["sent"] == ["w1 (writer)"], result
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        typed = [call for call in calls if call[:2] not in (["agent", "get"], ["agent", "wait"])]
        assert typed and all("p1" in call for call in typed), typed
        assert any("[investigation alpha] Note this." in " ".join(call) for call in typed)
        assert not any("send-keys" in call for call in calls)
    finally:
        holder.kill()
        holder.wait()
