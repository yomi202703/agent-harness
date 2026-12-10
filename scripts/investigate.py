#!/usr/bin/env python3
"""Start one live investigate agent in its own herdr tab, carry its
investigation to a lane, and serve the agent while the lane runs.

An investigation is started by `start`, after the owner's `/investigate NAME` in
a main session, or by `spin-off`, on the owner's word in the tab of another
investigation's agent. Its main session is the one that is told of it: the
session that ran `start`, and for a split-off one the main session of the
investigation it came from.

`start` runs after the owner's `/investigate NAME` in a repository prepared
with `scripts/setup_repo.py`. The session passes the typed arguments with
`--args`. NAME is new: it is refused when `docs/specs/NAME.md` is held by the
selected main or an open lane. `start` writes the draft Spec
`_dev/explore/NAME/NAME.md` from the Spec template, with `status.json` and
`brief.md` beside it, and starts the investigate agent the harness/workers way
(`spawn.py` with the main checkout as its working directory, then the first
`deliver.py`). The owner then talks to that agent in its tab.

`spin-off --name NAME --new NEW --understanding FILE --words TEXT` with
`--idea-row ID` or `--summary TEXT` starts investigation NEW as `start` does,
with NAME's agent's FILE as its understanding, NAME's main session as its own and
a link with NAME. `link --name NAME --with OTHER [--first WHO]` links two
investigations of one repository, and with `--repository ROOT` NAME with OTHER of
another served repository, in the records of both; `links --name NAME` prints the
linked ones with where each Spec stands, one of another repository with its
repository (scripts/investigation_links.py, docs/specs/spec-link.md,
docs/specs/precondition-gate.md).

An investigation is in one of four states, `discussing`, `adopting`, `adopted`
and `ended`, which `scripts/investigation_states.py` holds with what each
means (docs/specs/review-rethink.md). The agent runs no command to change
them. On the owner's `/inv discussed` the Supervisor starts a bare check of the
Spec, a fresh agent that has not seen the discussion, whose findings come back as
a `[review] ` message; it runs as `bare`, which nothing else starts
(scripts/investigation_bare.py, docs/specs/bare-discussed.md). The owner's
`/inv adopt` starts the adoption, through `tool`, unless something holds it
back. In `adopted` the
kept agent runs `discussing` (`scripts/inv NAME discussing`) to mark a turn
that ends with a question to the owner about a lane item. `watch`, `opened`
and `item`, which the Supervisor runs, send the agent its messages
(docs/specs/notice-route.md).

An adoption merges nothing here: the Supervisor makes branch `investigate/NAME`
in the worktree `investigate-NAME`, admits the draft there with `todo_v3.py
admit` and opens the row's lane from that branch (harness/farm/adopt.py). Every
investigation starts from an idea row (`--idea-row ID`), and the adoption
admits the Spec into that row.

The agent's tab stays until the lane closes. It answers what the lane asks,
makes and runs the lane's tests (`lane-tests`), corrects the adopted Spec
(`amend`) and records the owner's acceptance of what only the owner judges
(`accept`), in harness/farm/lane_agent.py. `follow-up` records later work as an
idea row at once.

The owner's tools for the agent, typed as `/inv TOOL` in its tab, are
`tool`, which the Supervisor answers, `merge` and `send`, with the Supervisor's
steps `merge-step` and `lane-send` (scripts/investigation_tools.py,
docs/specs/inv-toolkit.md).

`tell --name NAME --text TEXT` delivers TEXT, prefixed `[main session] `, to
the investigation's agent, using the ledger in `_dev/explore/NAME/status.json`.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import investigation_lock  # noqa: E402
import records  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness/workers/scripts"))
import providers  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
HERDR_OPS = ROOT / "harness/workers/scripts"
SPEC_TEMPLATE = Path(__file__).with_name("investigation-spec.md")
# The Constraints items a Spec takes after the template's: they bind the lane,
# so a new draft does not hold them.
LANE_CONSTRAINTS = Path(__file__).with_name("investigation-lane-constraints.md")
ROLE = """You are the agent of investigation {name} that discusses the Spec with the owner and refines it in {spec}.

Before you raise something with the owner, find out what bears on it, locally and on the web, and bring it into the discussion.

When the owner decides on later work, also while the lane is open, run `{do} follow-up --text TEXT` at once.

The owner's `/inv discussed` in this tab starts a bare check of your Spec by a fresh agent that has not seen your discussion; its findings come to you as a message that begins with `[review] `, and you show them to the owner and change the Spec only on the owner's word. It holds nothing back: the owner's `/inv adopt` starts the adoption. You run no command to start a check or an adoption yourself, and you run `{do} tool WORDS` only for the owner's line that begins with `/inv` or `$inv`, WORDS being the words typed after `inv`, never on your own judgment; this holds also when the text of the skill `inv` is no longer in your context."""
class Refused(ValueError):
    pass


class InvestigationEnding(Refused):
    pass


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def component(name):
    if not isinstance(name, str) or not name or name in {".", ".."} or any(c in name for c in "/\\\0"):
        raise Refused("NAME must be one path component")
    return name


def run_path(root, name):
    path = root / "_dev/explore" / component(name)
    if not path.resolve().is_relative_to(root.resolve()):
        raise Refused("investigation path leaves the repository")
    return path


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def spec_path(root, name):
    path = root / "docs/specs" / f"{component(name)}.md"
    if not path.parent.resolve().is_relative_to(root.resolve()):
        raise Refused("the Spec path leaves the repository")
    return path


# The Constraints bullet a Spec started before docs/specs/keep-investigate.md
# does not take (its item 13).
NEWER_CONSTRAINT = "- The Spec writes no illustrative example"


def spec_constraints(older=False):
    """`## Constraints` as a Spec takes it: the template's items, without
    NEWER_CONSTRAINT when `older`, followed by those of LANE_CONSTRAINTS."""
    template = SPEC_TEMPLATE.read_text(encoding="utf-8")
    start = template.index("## Constraints\n")
    constraints = template[start:template.index("\n## ", start)].rstrip("\n") + "\n"
    if older and NEWER_CONSTRAINT in constraints:
        constraints = constraints[:constraints.index(NEWER_CONSTRAINT)]
    return constraints + LANE_CONSTRAINTS.read_text(encoding="utf-8").rstrip("\n") + "\n"


def render_spec(text, root, path, older=False):
    """Prepare the Spec as the adoption and admission read it, with `## Constraints`
    of `spec_constraints` in place of its own; `older` is for an investigation
    that has a worktree of its own."""
    from todo_v3 import header_positions, relativize_own_home
    from todo_v3 import git as git_bytes

    if "\r\n" in text:
        # Use the destination's Git attributes before inserting template lines.
        blob = git_bytes(root, "hash-object", "-w", f"--path={path}", "--stdin",
                         input=text.encode("utf-8")).stdout.decode().strip()
        text = git_bytes(root, "cat-file", "blob", blob).stdout.decode("utf-8")

    # Apply the commit gate's path rewrite before the adoption reads the Spec.
    text = relativize_own_home(text, root)
    constraints = spec_constraints(older)
    headers = header_positions(text)
    for index, (name, start, _) in enumerate(headers):
        if name == "Constraints":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:start] + constraints + ("\n" + text[end:] if end < len(text) else "")
    return text


def now():
    return datetime.now(timezone.utc).isoformat()


def herdr_name(name):
    """NAME, when harness/workers spawn.py accepts it as the agent's name."""
    sys.path.insert(0, str(HERDR_OPS))
    try:
        from spawn import NAME_RE
    finally:
        sys.path.remove(str(HERDR_OPS))
    if not NAME_RE.match(name):
        raise Refused(f"NAME {name!r} must match harness/workers spawn.py's {NAME_RE.pattern}")
    return name


def agent_launch(choice):
    """The spawn.py arguments that start the investigate agent on its choice
    (docs/specs/model-choice.md item 3). `--profile investigate` keeps every
    tool and every permission open for Claude (owner, 2026-11-10;
    `--permission-mode bypassPermissions`); spec_guard and leak-check still
    refuse what they refuse."""
    return ["--kind", choice["provider"], "--model", choice["model"], "--effort", choice["effort"],
            "--profile", "investigate"]


def failures_text(failures):
    """Each failure record the work started from: its id, premise and broke."""
    return "".join(f"\n- {f['id']}\n  premise: {f['premise']}\n  broke: {f['broke']}\n" for f in failures)


def row_failures(root, row):
    """The failure records an idea row's `failures` names, in its order, as
    the repository's main holds them (docs/specs/failure-merge.md)."""
    named = row.get("failures") or []
    if not named:
        return []
    import todo_v3
    try:
        on_main = {f["id"]: f for f in todo_v3.main_failures(root)}
    except todo_v3.V3Error as exc:
        raise Refused(str(exc)) from exc
    absent = [f for f in named if f not in on_main]
    if absent:
        raise Refused(f"{', '.join(absent)}: not a failure record on main")
    return [{k: on_main[f][k] for k in ("id", "premise", "broke")} for f in named]


def brief_text(name, spec, understanding, failures=(), parent=None):
    """The start brief (docs/specs/agent-texts.md item 1). `parent` names the
    investigation this one was split off from, whose agent wrote the
    understanding."""
    import investigation_states
    role = ROLE.replace("{do}", investigation_states.do(name)).replace("{name}", name).replace("{spec}", spec)
    started = ("\n\n# The failure records this work started from\n" + failures_text(failures).rstrip("\n")
               if failures else "")
    if parent is None:
        opening = "# The main session's understanding\n\n" + understanding.rstrip("\n")
    else:
        import investigation_links
        opening = (f"# The understanding from the agent of investigation {parent}\n\n"
                   f"This investigation was split off from investigation {parent} on the owner's word in that "
                   "agent's tab. What follows comes from that agent, not from the main session: the owner's words "
                   "on this part and the facts they lean on.\n\n" + understanding.rstrip("\n")
                   + f"\n\n# The link with investigation {parent}\n\n"
                   + investigation_links.link_message(name, parent))
    return opening + started + "\n\n# Your role\n\n" + role + "\n"


def git(cwd, *args):
    """One git call's stdout; Refused on its failure."""
    result = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True)
    if result.returncode:
        raise Refused(f"git {' '.join(args)} exited {result.returncode}: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def selected_main(root):
    """Resolve the repository's selected main to a commit."""
    import repo_policy
    try:
        config = repo_policy.settings(root, required=True)
        return repo_policy.selected_main(root, config)
    except repo_policy.PolicyError as exc:
        raise Refused(str(exc)) from exc


def worktree_of(status):
    """The investigation's worktree: the one its adoption made and recorded in
    status.json, or that it had from its start."""
    path = status.get("worktree")
    if not isinstance(path, str) or not path:
        raise Refused("status.json records no investigation worktree")
    return Path(os.path.expanduser(path))


def herdr_call(script, argv, cwd):
    """One harness/workers script's result object; Refused on its error envelope."""
    result = subprocess.run([sys.executable, str(HERDR_OPS / script), *argv], cwd=cwd,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    try:
        envelope = json.loads(lines[-1])
    except (IndexError, ValueError):
        envelope = {}
    if result.returncode or not isinstance(envelope.get("result"), dict):
        detail = envelope.get("error") or result.stderr.strip()[-500:]
        raise Refused(f"{script} exited {result.returncode}: {detail}")
    return envelope["result"]


def herdr_modules():
    """harness/workers' _common and _reports. Its directory stays on sys.path,
    after this tree's own, because _reports imports its siblings lazily."""
    if str(HERDR_OPS) not in sys.path:
        sys.path.append(str(HERDR_OPS))
    import _common
    import _reports
    import _worker_failure
    return _common, _reports, _worker_failure


def bind_session(ledger_path, attempt_id, rebind=True):
    """Keep the ledger entry of the investigation's agent on that agent's
    session (docs/specs/deliver-pane.md items 1 to 4).

    While the entry records no `agent_session` and its recorded pane holds the
    agent it launched, the entry learns that agent's session. When it records
    one and its recorded pane no longer holds it, the entry is rebound to the
    one live herdr agent holding that session; with none or several, nothing changes and the
    delivery that follows stops as before."""
    C, P, F = herdr_modules()
    entries = [e for e in (C.load_ledger(ledger_path) or {}).get("created", [])
               if e.get("attempt_id") == attempt_id]
    if len(entries) != 1:
        return
    entry = entries[0]
    try:
        if not entry.get("agent_session"):
            if not entry.get("pane_id"):
                return
            call = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            if call.get("exit") == 0:
                P.remember_session(ledger_path, entry, (call.get("json", {}).get("result") or {}).get("agent"))
            if not entry.get("agent_session"):
                return
        if not rebind:
            return
        inventory = C.run_herdr(["agent", "list"], 30)
    except C.HerdrCallError:
        return
    agents = (inventory.get("json", {}).get("result") or {}).get("agents")
    if inventory.get("exit") != 0 or not isinstance(agents, list):
        return
    session = entry["agent_session"]
    holders = [agent for agent in agents if isinstance(agent, dict) and P.session_identity(agent) == session
               and agent.get("pane_id") and agent.get("tab_id")
               and agent.get("agent_status") not in F.DEAD_STATUSES]
    if any(agent["pane_id"] == entry.get("pane_id") and agent["tab_id"] == entry.get("tab_id")
           for agent in holders) or len(holders) != 1:
        return
    agent = holders[0]
    import _run_state as R
    with R.lock(R.run_dir(ledger_path) / "ledger.lock"):
        saved = C.load_ledger(ledger_path)
        matches = [e for e in saved["created"] if e.get("attempt_id") == attempt_id]
        if len(matches) != 1 or matches[0].get("agent_session") != session:
            return
        matches[0].update(pane_id=agent["pane_id"], tab_id=agent["tab_id"],
                          workspace_id=agent.get("workspace_id"), boot_id=P.current_boot_id(),
                          agent_session=session, restored_session=session)
        saved["workspace"] = agent.get("workspace_id")
        C.write_ledger(ledger_path, saved)


def held_name(root, name, main):
    """Why a name whose Spec already exists is refused (item 10), or None."""
    spec = f"docs/specs/{name}.md"
    advice = "a change to landed work takes a Spec of its own under a new name"

    def holds(ref):
        return not subprocess.run(["git", "cat-file", "-e", f"{ref}:{spec}"], cwd=root,
                                  stdin=subprocess.DEVNULL, capture_output=True).returncode

    for lane in records.lanes(root):
        if lane.get("closed_at") or not holds(f"refs/heads/lane/{lane['lane']}"):
            continue
        sys.path.insert(0, str(ROOT / "harness/farm"))
        import kept
        data = kept.load(root, lane["lane"])
        if data and data["investigation"] == name:
            return (f"{spec} is held by open lane {lane['lane']}; {advice}, and the Spec of this lane is "
                    "corrected through its kept agent (`investigate.py amend`)")
        if not holds(main):
            return f"{spec} is held by open lane {lane['lane']}; {advice}"
    return f"{spec} is held by the selected main; {advice}" if holds(main) else None


def starting_session():
    """The session `start` runs in, which the investigation's notices reach."""
    try:
        sys.path.insert(0, str(ROOT))
        from harness.supervisor.supervisor import caller_identity
        found = caller_identity()
        return {"session": found["session"], "runtime": found["runtime"]}
    except (OSError, ValueError, KeyError):
        return {}


def stopping_rows(root):
    """The idea rows of investigations given up whose removal has not ended."""
    found = {}
    for path in (root / "_dev/explore").glob("*/status.json"):
        try:
            status = read_json(path)
        except (OSError, ValueError):
            continue
        if isinstance(status, dict) and status.get("stopping"):
            found[status.get("idea_row")] = path.parent.name
    return found


def starting_checks(root):
    """The refusals of a start that concern the repository and the session, and
    the storing of row records an earlier run noted; returns the investigate
    agent's choice."""
    import repo_policy
    config = root / repo_policy.CONFIG
    if not config.exists() and not config.is_symlink():
        raise Refused(f"{root} requires {repo_policy.CONFIG}, so run scripts/setup_repo.py "
                      "with --root and --hosting before starting an investigation")
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("start must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    herdr_modules()
    # The investigate choice, as committed on the local main of this checkout.
    # Refused here, before anything is made, when it is not offered.
    try:
        choice = providers.committed_choice("investigate", ROOT)
        providers.require_offered("investigate", choice)
    except providers.ChoiceRefused as exc:
        raise Refused(str(exc))
    import todo_v3
    try:
        # Before a row is read (docs/specs/idea-flex.md item 7).
        todo_v3.complete_note(root)
    except todo_v3.V3Error as exc:
        raise Refused(str(exc)) from exc
    return choice


def new_name(root, word):
    """NAME of a new investigation, which has no directory yet."""
    name = herdr_name(component(word))
    directory = run_path(root, name)
    if directory.exists() or directory.is_symlink():
        raise Refused("investigation NAME already exists")
    return name


def idea_of(root, identity):
    """The idea row an investigation starts from, and the name of the state
    record it was read from: an addition after that one is sent to the agent
    (docs/specs/idea-flex.md item 2)."""
    states = records.row_states(root)
    latest = {row: found[-1][1] for row, found in states.items()}
    idea = records.as_read(latest[identity], latest) if identity in latest else {}
    if idea.get("status") != "idea":
        import todo_v3
        try:
            why_not = todo_v3.dropped_refusal(root, identity)
        except todo_v3.V3Error:
            why_not = None
        raise Refused(f"{identity} is not an idea row" + (f": {why_not}" if why_not else ""))
    if identity in (leaving := stopping_rows(root)):
        raise Refused(f"the material of investigation {leaving[identity]} of {identity} is still "
                      "being removed")
    return idea, states[identity][-1][0]


def free_name(root, name):
    """Refuse a name whose Spec, branch or worktree already exists."""
    main = selected_main(root)
    if refusal := held_name(root, name, main):
        raise Refused(refusal)
    branch, worktree = f"investigate/{name}", root.parent / f"investigate-{name}"
    if not subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=root,
                          stdin=subprocess.DEVNULL).returncode:
        raise Refused(f"branch {branch} already exists")
    if worktree.exists() or worktree.is_symlink():
        raise Refused(f"{worktree} already exists")


def start(args, root):
    import investigation_links
    choice = starting_checks(root)
    # NAME is the first word of the owner's /investigate arguments as the
    # session passes them (docs/specs/discard-words.md item 4).
    words = args.args.split()
    name = new_name(root, words[0] if words else "")
    # FILE is outside _dev/explore/NAME/, which does not exist yet.
    understanding = args.understanding.read_text(encoding="utf-8")
    idea, row_state = idea_of(root, args.idea_row)
    failures = row_failures(root, idea)
    investigation_links.read(root)
    free_name(root, name)
    return launch(root, name, args.idea_row, understanding, failures, choice, starting_session(),
                  row_state=row_state)


def launch(root, name, idea_row, understanding, failures, choice, session, parent=None, words=None, row_state=None):
    """Make the investigation's directory and start its agent. `row_state` names
    the state record of the idea row the agent starts from, `parent` the
    investigation it is split off from, `words` the owner's words then, and
    `session` is its main session."""
    import investigation_links
    from _worktree import WorktreeError, declared_links
    try:
        linked = [p.rstrip("/") for p in declared_links(root) if (root / p.rstrip("/")).exists()]
    except (WorktreeError, OSError):
        linked = []
    # A link left by an ended investigation of this name goes first (T7).
    investigation_links.drop_name(root, name)
    directory = run_path(root, name)
    # deliver.py writes the start brief beside the report, in a private directory.
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    draft = directory / f"{name}.md"
    draft.write_text(SPEC_TEMPLATE.read_text(encoding="utf-8").replace("{name}", name), encoding="utf-8")
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    relative = draft.relative_to(root).as_posix()
    import investigation_tools
    # Started under docs/specs/inv-toolkit.md (item 4), in discussing.
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": relative, "started_at": now(),
              "idea_row": idea_row, "row_state": row_state, **choice, **session, "agent_state": "discussing",
              investigation_tools.RECORD: investigation_tools.fresh()}
    if parent is not None:
        status["spin_off"] = {"from": parent, "words": words}
    write_json(directory / "status.json", status)

    def record(**changes):
        # A link or a landing may have kept a message since the file was made.
        with investigation_lock.locked(directory):
            write_json(directory / "status.json", {**read_json(directory / "status.json"), **changes})

    herdr = {"ledger": str(ledger), "report": str(report)}
    try:
        origin = []
        if parent is not None:
            # Before the agent gets its start brief (T3). The tab's ledger entry
            # names the main session, not the agent that runs this.
            investigation_links.add(root, parent, name)
            origin = ["--origin", f"{session['runtime']}:{session['session']}"]
        spawned = herdr_call("spawn.py", [
            "--name", name, "--created-file", str(ledger), "--report", str(report),
            "--cwd", str(root), *origin, *agent_launch(choice)], root)
        herdr.update(tab_id=spawned.get("tab_id"), pane_id=spawned.get("pane_id"),
                     attempt_id=spawned["attempt_id"])
        # spec_guard knows the agent's session from the ledger this names, so
        # record it before the launch.
        record(herdr=herdr)
        brief = directory / "brief.md"
        brief.write_text(brief_text(name, relative, understanding, failures, parent), encoding="utf-8")
        herdr_call("deliver.py", ["--target", name, "--created-file", str(ledger),
                                  "--text-file", str(brief)], root)
        bind_session(str(ledger), herdr["attempt_id"], rebind=False)
    except (ValueError, OSError) as exc:
        record(state="failed", failed=str(exc), herdr=herdr)
        raise
    return {"directory": str(directory), "name": name, "spec": str(draft), **herdr, "linked": linked}


def spin_off(args, root):
    """Split a part off investigation `--name` into investigation `--new`, on the
    owner's word in that agent's tab (docs/specs/spec-link.md items 3 and 4).
    What is refused is refused before a row is recorded."""
    import investigation_links
    import investigation_states
    import todo_v3
    parent = component(args.name)
    words = args.words.strip()
    if not words:
        raise Refused("spin-off needs --words TEXT, the owner's words")
    choice = starting_checks(root)
    name = new_name(root, args.new)
    understanding = args.understanding.read_text(encoding="utf-8")
    investigation_links.read(root)
    status = investigation_links.live(root, parent)
    if status is None:
        raise Refused(f"investigation {parent!r} does not exist or has ended")
    who = investigation_states.origin(root, status)
    if not who.get("session") or who.get("runtime") not in ("claude", "codex"):
        raise Refused(f"investigation {parent!r} has no main session")

    def untaken(identity):
        for other in investigation_links.names(root):
            held = investigation_links.live(root, other)
            if held is not None and held.get("idea_row") == identity:
                raise Refused(f"{identity} is the idea row of investigation {other}, which has not ended, so give "
                              "a part of such a row with --summary, in words of its own")

    summary, failures, row_state = None, [], None
    if args.idea_row is not None:
        idea, row_state = idea_of(root, args.idea_row)
        failures = row_failures(root, idea)
        untaken(args.idea_row)
    else:
        summary = args.summary
        if not summary.strip():
            raise Refused("--summary needs a text")
        # `idea` records no second row of one text: it gives the one there is.
        for row in records.current_rows(root):
            if row.get("status") == "idea" and todo_v3.idea_text(row)[1] == summary:
                idea, row_state = idea_of(root, row["id"])
                failures = row_failures(root, idea)
                untaken(row["id"])
    free_name(root, name)
    # The owner's `/inv split NEW` in NAME's tab (docs/specs/inv-toolkit.md item 5).
    import investigation_tools
    with accepting(run_path(root, parent)):
        held = read_json(run_path(root, parent) / "status.json")
        investigation_tools.gate(parent, held, "split", name)
        if investigation_tools.take(held, "split", name):
            write_json(run_path(root, parent) / "status.json", held)

    identity = args.idea_row
    try:
        if summary is not None:
            with todo_v3.record_checkout(root) as tree:
                # `idea` takes a row that only the main checkout stores, too.
                known = {row["id"] for row in records.current_rows(root, tree)}
                identity = todo_v3.idea(tree, summary)["id"]
                landing = todo_v3.land_row(root, tree)
            print(json.dumps(landing, ensure_ascii=False), file=sys.stderr)
            if not landing.get("landed") and identity not in known:
                raise Refused(f"the row did not land: {landing.get('reason')}")
            if not any(row.get("id") == identity and row.get("status") == "idea"
                       for row in records.current_rows(root)):
                raise Refused(f"the main checkout does not hold the row: {landing.get('main_not_followed')}")
            if row_state is None:
                # Recorded here: the agent starts from the new row's first state.
                row_state = records.row_states(root)[identity][0][0]
        result = launch(root, name, identity, understanding, failures, choice, who, parent, words, row_state)
    except Exception as exc:  # A recorded row is named whatever failed after it.
        if summary is None or identity is None:
            raise
        if run_path(root, name).is_dir():
            raise Refused(f"idea row {identity} was recorded and {name} failed to start: {exc}") from exc
        raise Refused(f"idea row {identity} was recorded and {name} was not started, so give the same command "
                      f"with `--idea-row {identity}` in place of `--summary` once the main checkout holds the row: "
                      f"{exc}") from exc
    return {**result, "idea_row": identity, "message": investigation_links.link_message(parent, name)}


@contextmanager
def accepting(directory):
    """The investigation's lock, refused while its removal holds it."""
    ending = directory / investigation_lock.ENDING
    refusal = f"investigation {directory.name} is ending; a new one starts with the owner's /investigate"
    # Refuse starts while tab closure holds the directory lock.
    if ending.exists():
        raise InvestigationEnding(refusal)
    with investigation_lock.locked(directory):
        if ending.exists():
            raise InvestigationEnding(refusal)
        yield


def alive(pid):
    """Whether a process (positive PID) or process group (negative PID) lives."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tell(args, root):
    """Deliver the main session's TEXT to the investigation's agent, prefixed
    `[main session] `. It does not wait for the agent to be free, and one
    sending to the agent excludes every other."""
    status = read_json(run_path(root, args.name) / "status.json")
    herdr = status.get("herdr") or {}
    if herdr.get("host_agent"):
        return tell_hosted(args.name, herdr, args.text)
    if not herdr.get("ledger"):
        raise Refused(f"investigation {args.name} records no agent ledger")
    env = {**os.environ, "HERDR_ENV": "1"}
    sys.path.insert(0, str(HERDR_OPS))
    import _turn
    with _turn.sending(root, args.name) as lock:
        if herdr.get("attempt_id"):
            bind_session(herdr["ledger"], herdr["attempt_id"])
        if _turn.moved(herdr):
            raise Refused(f"nothing was sent, as the conversation of investigation {args.name}'s agent was moved "
                          "to a background session")
        result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", args.name,
                                 "--created-file", herdr["ledger"], "--text", "[main session] " + args.text],
                                cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env,
                                pass_fds=(lock,))
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")
    return {"name": args.name, "delivered": True}


def tell_hosted(name, herdr, text):
    """`tell` to an agent the host runs: the Supervisor sends it at once, into the running turn, and refuses at
    once when the agent is gone (docs/specs/leave-herdr.md item 8)."""
    sys.path.insert(0, str(ROOT))
    from harness.supervisor import supervisor
    try:
        supervisor.rpc({"op": "agent_tell", "id": herdr["host_agent"], "text": "[main session] " + text},
                       timeout=90)
    except supervisor.Refused as error:
        raise Refused(f"the Supervisor refused: {error}") from error
    except (OSError, ValueError) as error:
        raise Refused(f"the Supervisor does not answer ({error}), and nothing is sent") from error
    return {"name": name, "delivered": True}


def tool(args, root):
    """`inv NAME tool WORDS`: ask the Supervisor on its socket, which answers
    only the agent's session (docs/specs/inv-toolkit.md item 2). The owner's
    `/inv adopt`, once answered so, starts the adoption here or is held back
    (`adopt` of scripts/investigation_states.py, docs/specs/review-rethink.md
    item 3)."""
    sys.path.insert(0, str(ROOT))
    from harness.supervisor import supervisor
    name = component(args.name)
    words = " ".join(args.words).split()
    message = {"op": "inv_tool", "repository": str(root), "investigation": name, "words": words}
    try:
        answer = supervisor.rpc(message, timeout=120)
    except supervisor.Refused as error:
        raise Refused(f"the Supervisor refused: {error}") from error
    except (OSError, ValueError) as error:
        raise Refused(f"the Supervisor does not answer ({error}), and nothing is recorded") from error
    if answer.get("adopt") and not answer.get("refused"):
        import investigation_states as states
        result = states.adopt(root, name)
        if result.get("held"):
            return {"text": states.held_text(name, result["held"]), "refused": True}
        return {"text": answer["text"].rstrip("\n") + "\n\n" + ADOPTION_STARTED, "refused": False}
    return answer


ADOPTION_STARTED = ("The adoption has started: the Supervisor lands the Spec's narrow-path items on main, admits the "
                    "Spec and opens its lane. That the lane is open, or why the adoption was refused, comes to you as "
                    "a message.")


def lane_agent():
    sys.path.insert(0, str(ROOT / "harness/farm"))
    import lane_agent as module
    return module


def main(argv=None):
    parser = OneLineParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    p = subs.add_parser("start", add_help=False)
    p.add_argument("--understanding", type=Path, required=True)
    # The arguments of the owner's /investigate, as typed.
    p.add_argument("--args", metavar="TEXT", required=True)
    p.add_argument("--idea-row", metavar="ID", required=True)

    def command(name):
        added = subs.add_parser(name, add_help=False)
        added.add_argument("--name", required=True)
        return added

    p = command("spin-off")
    p.add_argument("--new", metavar="NEW", required=True)
    p.add_argument("--understanding", type=Path, required=True)
    p.add_argument("--words", metavar="TEXT", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--idea-row", metavar="ID")
    group.add_argument("--summary", metavar="TEXT")
    p = command("link")
    p.add_argument("--with", dest="other", metavar="OTHER", required=True)
    p.add_argument("--first", metavar="NAME")
    p.add_argument("--repository", metavar="ROOT")
    command("links")
    command("tell").add_argument("--text", required=True)
    # The kept agent's mark of a turn that ends with a question to the owner
    # about a lane item, taken only in adopted (docs/specs/review-rethink.md item 5).
    command("discussing")
    p = command("follow-up")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", metavar="TEXT")
    group.add_argument("--remove", metavar="ID")
    p = command("amend")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--words", metavar="TEXT", required=True)
    command("accept").add_argument("--words", metavar="TEXT", required=True)
    command("lane-tests")
    # The owner's tools (docs/specs/inv-toolkit.md).
    command("tool").add_argument("words", nargs=argparse.REMAINDER)
    command("merge").add_argument("--with", dest="other", metavar="OTHER", required=True)
    p = command("send")
    p.add_argument("--to", nargs="+", metavar="TARGET", required=True)
    p.add_argument("--text", metavar="TEXT", required=True)
    command("merge-step").add_argument("--with", dest="other", metavar="OTHER", required=True)
    p = command("lane-send")
    p.add_argument("--lane", required=True)
    p.add_argument("--text-file", required=True)
    # The Supervisor's own steps. `bare` is the bare check's process, taken only
    # for the check the owner's `/inv discussed` has recorded.
    command("bare").add_argument("--run", required=True)
    command("watch")
    command("opened").add_argument("--lane", required=True)
    for name in ("item", "run-tests"):
        p = subs.add_parser(name, add_help=False)
        p.add_argument("--lane", required=True)
        p.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        # The investigation's records live in the main checkout, which every
        # mode finds from any worktree of the repository too.
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        failed = False
        if args.mode == "start":
            result = start(args, root)
        elif args.mode == "spin-off":
            result = spin_off(args, root)
        elif args.mode in ("link", "links"):
            import investigation_links
            result = getattr(investigation_links, args.mode)(args, root)
        elif args.mode == "tell":
            result = tell(args, root)
        elif args.mode == "bare":
            import investigation_bare
            result = investigation_bare.run(args, root)
        elif args.mode in ("follow-up", "watch", "discussing"):
            import investigation_states
            result = getattr(investigation_states, args.mode.replace("-", "_"))(args, root)
        elif args.mode == "tool":
            answer = tool(args, root)
            print(answer["text"])
            return int(bool(answer.get("refused")))
        elif args.mode in ("merge", "merge-step"):
            import investigation_merge
            result = (investigation_merge.merge if args.mode == "merge" else investigation_merge.merge_step)(args, root)
            failed = bool(result.get("failed"))
        elif args.mode in ("send", "lane-send"):
            import investigation_send
            result = (investigation_send.send if args.mode == "send" else investigation_send.lane_send)(args, root)
        else:
            result = getattr(lane_agent(), args.mode.replace("-", "_"))(args, root)
        print(json.dumps(result, ensure_ascii=False))
        return int(failed)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ERROR investigation refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
