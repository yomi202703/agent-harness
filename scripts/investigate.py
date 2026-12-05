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
investigations of one repository, and `links --name NAME` prints the linked ones
with where each Spec stands (scripts/investigation_links.py,
docs/specs/spec-link.md).

The agent, or a main session, runs `state --name NAME STATE` with `escalation`,
`checking` or `stopped [--summary TEXT]`. `scripts/investigation_states.py` holds
what each does and what each of the states `escalation`, `checking`, `adopting`,
`adopted` and `ended` means (docs/specs/auto-adopt.md): a Spec in which a review
finds nothing is adopted by itself, by the review's end or by `checking`, and the
opening of the lane follows; `escalation` holds it back.
`bare` runs one review of the current Spec in a fresh session, outside the
checkout, which reads the Spec, the adopted Specs, the drafts of the other
investigations and the web, with the checklist and the Spec writing rules, and
no code (docs/specs/bare-specs.md). It appends to `bare-history.json` a
completed review's findings, `checked` list, a hash over its prompt and files
and, for a doubting review, the text under `## Aim`, records the result as a
message for the agent and publishes the report. What a review is given is
gathered by scripts/investigation_review.py; the review text, answer form and
runtime calls are in harness/barecheck/scripts/bare.py. `watch`,
`opened` and `item`, which the Supervisor runs, send the agent its messages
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

`tell --name NAME --text TEXT` delivers TEXT, prefixed `[main session] `, to
the investigation's agent, and `report --name NAME` prints the newest review
summary published for it, or says none is published yet; both use the ledger
in `_dev/explore/NAME/status.json`.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness/barecheck/scripts"))
import bare as barecheck  # noqa: E402
import investigation_lock  # noqa: E402
import records  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness/workers/scripts"))
import providers  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
HERDR_OPS = ROOT / "harness/workers/scripts"
SPEC_TEMPLATE = Path(__file__).with_name("investigation-spec.md")
# The rules on what a Spec holds that no command keeps: `scripts/todo_v3.py`
# checks the form of its headings and `render_spec` puts `## Constraints` in place.
SPEC_RULES = """A section other than `## Scope` and `## Verification` may be empty.
`## Aim` says in a few sentences what the work is for and what will show, in
use, that it got there.
`## Scope` states the finished behaviour and names the relevant files, not
steps; their order is the implementing agent's plan unless the order is itself
a contract of the finished work.
`## Verification` says how the work is checked, in one or more items and
nothing else. An item begins a line with `- Test: ` or `- Owner: ` and goes on
over the indented lines after it. Each item says what is checked, as behaviour
seen in use, and where it is checked: from where the work is started, and what
of it runs for real. A `Test:` item is something a test can decide before the
work lands, what the work must not do included, with the same result each time
and without an act that cannot be undone. What only use after landing can show
is a Follow-up. An `Owner:` item is something only the owner's eye can decide,
and only that. It names a reference by the path `_dev/explore/references/`
followed by the file's name and says in words what of it is wanted. The lane
stops for the owner's look when the Spec has such an item.
`## Preconditions` identifies the completed outside work Scope relies on. It
records completed human actions and other prerequisites outside the lane, such
as a choice the owner has made, a permission or input already available, or
another row's work that has already landed on main.
`## Constraints` holds the template's text.
`## Non-goals` holds exclusions only: what the work does not do.
`## Follow-ups` holds work the owner decides to do after this Spec lands and
work that can only happen then, such as running the built thing on a real
outside service. Use one top-level `- ` item per piece of work and state what
it is asked to do in your own sentence.
A Spec says what the finished work is and does, and gives no reason, history
or source for it: no quoted words of the owner, no measurement, no design that
was not taken and no record named as the ground of a statement.
A Spec holds no test case for the work, in `## Verification` or elsewhere: no
test code, and no test runner, test file, test name or command line that runs a
test, which the work adds or is judged by. The commands of the work itself may
be named, as what the work builds in `## Scope` and as where an item of
`## Verification` starts it. A test the work removes is named as a removal. A
lane is judged by the repository's common check, by the lane tests made from the
`Test:` items, and by the owner's acceptance where there are `Owner:` items.
The Spec names no decision unit or relation to be written and does not say which
decision it changes.
A Spec that replaces existing code, text or behaviour states in its Scope that
the old version is removed, naming it, and names every `.md` file outside
`docs/specs/` and `_dev/` that describes the old version, to be rewritten or
removed in the same work. A Spec under `docs/specs/` is never named for
rewriting: admitted Specs stay as they were adopted.
Scope respects Constraints and excludes outcomes assigned to Non-goals or
Follow-ups.
A Spec whose work keeps a state that a later step or another actor acts
on (a life cycle, a lock, a queue, a retry, a record whose field moves
through values) gives each state machine one Markdown table, standing in the
item of Scope it belongs to without a heading of its own and referred to by
its row ids, with the columns `row`, `current state`, `event`, `condition`,
`next state` and `action`. Row ids are `T1`, `T2` and on, each used once in
the Spec, and the first row's current state is the initial one. In every
state, each event the table names, and any other event, is covered by a row of
its own or by a row whose event is `*`, which stands for every event the state
has no row of its own for. Of the rows of one state and event, the first whose
condition holds applies, and the last one's condition is `otherwise`, or `—`
when it is the only one.
A Spec worked in parallel with others describes its own part only. What several
parts share is defined in the Spec whose work provides it. Another Spec that
relies on it states only what its own work needs of it, so that it can be built
and reviewed without the other Spec.
State each fact once, in the item or table row it belongs to. Elsewhere, refer
to it by its item number or row id instead of restating it."""
ROLE = """You are the investigate agent of investigation {name}. You talk with the
owner in this tab and write the Spec in the prepared file {spec}.

Ask the owner what only the owner can answer, and write no open choice as
settled.

Before you offer the owner a choice, look up the decision units of the
repository that bear on it (`docs/decisions/units/`, each read with
`python3 {decisions} show ID`), show the owner each with its reason, and ask
whether to keep or change it.

Record a choice the owner settles when it changes an earlier decision or its
reason will be wanted later, with its relations to the earlier units:
`python3 {decisions} unit`, the body on stdin, holding one line
`- supersedes: ID whole|partial DESCRIPTION`, `- constrained-by: ID DESCRIPTION`
or `- enabled-by: ID DESCRIPTION` for each earlier unit it relates to.

When the owner decides on later work, also while the lane is open, run
`python3 {script} follow-up --name {name} --text TEXT` at once.

Before you give the investigation up, ask the owner which of the units you
recorded no longer hold, and record newer ones for those.

Work out the items of the Spec's `## Verification` with the owner, and write
them after the owner agrees. Save the references the owner hands over in
`{directory}/references/`.

Neither offer the owner the go-ahead nor ask for it: a Spec in which a review
finds nothing is adopted by itself, and the state `escalation` holds it back.

Run `python3 {script} state --name {name} checking` by yourself whenever the
Spec holds every change decided and no question to the owner is open, also when
the last completed review found nothing in this text, since that is what starts
the adoption then. Do not run it when the last completed review read this text
and a review started now would be given nothing else than it was, which
`checking` prints as `unchanged`.

Run `python3 {script} state --name {name} escalation` before anything else when
you have a question for the owner, or when the owner says in the tab, during a
review, that something is to be added or to wait.

Run `python3 {script} state --name {name} stopped [--summary TEXT]` only on the
owner's word."""
# The limit on the use of the credentials among the linked inputs
# (d-ah-20261203-224947).
LINK_RULES = """These are gitignored paths of the main checkout. The credentials among them may
reach outside services as far as your investigation's experiments need, such as
calling an LLM API or writing to a test database, never a deploy, a change to a
production system or another act that cannot be undone."""
REPORT = """# investigation {name}

- Spec: {spec}
- Bare check: {state}, {summary}, at {at}.
"""

BARE_ATTEMPTS = 3
# Each `claude` call of a bare check gets the whole of it (owner, 2026-11-13).
BARE_TIMEOUT = 1800

# One line per Claude check's working directory; harness/farm/row_material.py reads it.
BARE_CLONES = "bare-clones.txt"
BARE_CODEX_SCRATCH = "bare-codex-scratch.txt"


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


def render_spec(text, root, path, older=False):
    """Prepare the Spec as review and admission read it, with the template's
    Constraints section in place of its own; `older` is for an investigation
    that has a worktree of its own."""
    from todo_v3 import header_positions, relativize_own_home
    from todo_v3 import git as git_bytes

    if "\r\n" in text:
        # Use the destination's Git attributes before inserting template lines.
        blob = git_bytes(root, "hash-object", "-w", f"--path={path}", "--stdin",
                         input=text.encode("utf-8")).stdout.decode().strip()
        text = git_bytes(root, "cat-file", "blob", blob).stdout.decode("utf-8")

    # Apply the commit gate's path rewrite before the bare check reads the Spec.
    text = relativize_own_home(text, root)
    template = SPEC_TEMPLATE.read_text(encoding="utf-8")
    start = template.index("## Constraints\n")
    constraints = template[start:template.index("\n## ", start)].rstrip("\n") + "\n"
    if older and NEWER_CONSTRAINT in constraints:
        constraints = constraints[:constraints.index(NEWER_CONSTRAINT)]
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


def states_text():
    """What each state of an investigation means, whole (docs/specs/auto-adopt.md
    item 1), as scripts/investigation_states.py holds it."""
    import investigation_states
    return investigation_states.states_explanation()


def brief_text(name, spec, understanding, failures=(), linked=(), parent=None):
    """The start brief. `parent` names the investigation this one was split off
    from, whose agent wrote the understanding."""
    role = (ROLE.replace("{script}", str(Path(__file__).resolve()))
            .replace("{directory}", f"_dev/explore/{name}")
            .replace("{decisions}", str(Path(__file__).resolve().with_name("new_decision.py")))
            .replace("{name}", name).replace("{spec}", spec))
    started = ("\n\n# The failure records this work started from\n" + failures_text(failures).rstrip("\n")
               if failures else "")
    inputs = "".join(f"\n- {path}" for path in linked) or "\n- (nothing was linked)"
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
    return (opening + started
            + "\n\n# Your role\n\n" + role
            + "\n\n# The states of an investigation\n\n" + states_text()
            + "\n\n# Linked inputs\n\n" + LINK_RULES + "\n" + inputs
            + "\n\n# Writing the Spec\n\n" + SPEC_RULES + "\n")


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
        raise Refused(f"{root} requires {repo_policy.CONFIG}; run scripts/setup_repo.py "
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
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": relative, "started_at": now(),
              "idea_row": idea_row, "row_state": row_state, **choice, **session, "agent_state": "escalation"}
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
        brief.write_text(brief_text(name, relative, understanding, failures, linked, parent), encoding="utf-8")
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
                raise Refused(f"{identity} is the idea row of investigation {other}, which has not ended; a part of "
                              "such a row is given with --summary, in words of its own")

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
            raise Refused(f"idea row {identity} was recorded; {name} failed to start: {exc}") from exc
        raise Refused(f"idea row {identity} was recorded and {name} was not started: {exc}. Once the main checkout "
                      f"holds the row, give the same command with `--idea-row {identity}` in place of "
                      "`--summary`") from exc
    return {**result, "idea_row": identity, "message": investigation_links.link_message(parent, name)}


@contextmanager
def accepting_bare(directory):
    ending = directory / investigation_lock.ENDING
    refusal = f"investigation {directory.name} is ending; a new one starts with the owner's /investigate"
    # Refuse starts while tab closure holds the directory lock.
    if ending.exists():
        raise InvestigationEnding(refusal)
    with investigation_lock.locked(directory):
        if ending.exists():
            raise InvestigationEnding(refusal)
        yield


@contextmanager
def codex_review_directory(directory):
    """Register the external scratch before starting the review."""
    parent = Path(tempfile.gettempdir()).resolve()
    if any((ancestor / ".git").exists() for ancestor in (parent, *parent.parents)):
        # Codex discovers checkout skills even with project instructions disabled.
        parent = Path("/tmp").resolve()
    path = parent / f"investigate-bare-{uuid.uuid4().hex}"
    with accepting_bare(directory):
        with (directory / BARE_CODEX_SCRATCH).open("a", encoding="utf-8") as scratch:
            scratch.write(f"{path}\n")
        path.mkdir(mode=0o700)
    try:
        yield path
    finally:
        shutil.rmtree(path)


def bare_check(directory, spec, content):
    """Review this Spec with the writing rules given to the investigate agent,
    beside the adopted Specs and the drafts, on the `bare` choice read when the
    check starts. Every attempt that gets as far as the reviewer gives it the
    same prompt and files; the record of a completed review holds their hash
    and, for a doubting one, the text under `## Aim`."""
    try:
        choice = providers.committed_choice("bare", ROOT)
        providers.require_offered("bare", choice)
    except providers.ChoiceRefused as exc:
        # Refused before anything starts, with the reason named.
        return {"state": "failed", "failed": [str(exc)], "attempts": 0}, []
    entry = providers.get(choice["provider"])
    with accepting_bare(directory):
        # row_material.py reads whose process group this check is while it runs.
        status = read_json(directory / "status.json")
        write_json(directory / "status.json", {**status, "bare_provider": entry.name})
    for stale in ["bare-brief.md", "bare-findings.json", *(f"bare-{n}.json" for n in range(1, BARE_ATTEMPTS + 1))]:
        (directory / stale).unlink(missing_ok=True)
    import investigation_review
    given = None
    failed = []
    for attempt in range(1, BARE_ATTEMPTS + 1):
        try:
            if given is None:
                # Gathered once: every later attempt is given the same.
                given = investigation_review.given(directory, spec, content)
                (directory / "bare-brief.md").write_text(given.prompt, encoding="utf-8")
            # The review starts outside the checkout on both runtimes, so
            # repository skills and git status cannot enter its context.
            with codex_review_directory(directory) as temporary:
                work = Path(temporary) / entry.name
                work.mkdir()
                # Claude Code keeps a project directory and a temporary tree
                # named after this working directory after it is gone; this
                # record ties them to the investigation, and so to its row
                # (docs/specs/work-placement.md item 2).
                if entry.keeps_project_dir:
                    with open(directory / BARE_CLONES, "a", encoding="utf-8") as clones:
                        clones.write(str(work.resolve()) + "\n")
                barecheck.write_specs(work, given.files)
                answer = barecheck.check_investigation(work, given.prompt, BARE_TIMEOUT, choice=choice)
                findings = answer["findings"]
                write_json(directory / f"bare-{attempt}.json", answer)
                write_json(directory / "bare-findings.json", findings)
                return {"state": "completed", "findings": len(findings), "attempts": attempt,
                        "choice": choice, "checked": answer["checked"], "given_sha256": given.sha256,
                        **({} if given.aim is None else {"aim": given.aim})}, findings
        except InvestigationEnding:
            raise
        except Exception as exc:
            failed.append(f"attempt {attempt}: {exc}")
    return {"state": "failed", "failed": failed, "attempts": BARE_ATTEMPTS, "choice": choice}, []


def adoption_refusal(directory, status, name, content):
    """Why the investigation's reviews do not allow the adoption of this text,
    or None: a review runs, or the text is not clean."""
    import investigation_states as states
    if bare_running(status) and status.get("agent_state") != "adopting":
        return f"a review of investigation {name!r} is running; adopt after it ends"
    why = states.not_clean(directory, status, content)
    return f"investigation {name!r}: {why}" if why else None


def state(args, root):
    """The agent's or a main session's `state` command."""
    import investigation_states
    return investigation_states.state(args, root)


def bare_running(status):
    group = status.get("bare_group")
    # The detached group can outlive its launcher, including while the report
    # is published after the review result has been written.
    return ((group and alive(-group))
            or (status.get("state") == "checking" and alive(status.get("bare_pid"))))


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


def publish_report_for(directory, root, name, status, findings):
    herdr = status["herdr"]
    record = status["bare"]
    report = Path(herdr["report"])
    Path(f"{report}.tmp").write_text(REPORT.replace("{name}", name).replace("{spec}", status["spec"])
                                     .replace("{state}", record["state"])
                                     .replace("{summary}", f"{len(findings)} findings")
                                     .replace("{at}", now()), encoding="utf-8")
    # publish_report.py prints nothing; its exit code is the result.
    subprocess.run([sys.executable, str(HERDR_OPS / "publish_report.py"), "--report", str(report),
                    "--attempt-id", herdr["attempt_id"]], cwd=root, stdin=subprocess.DEVNULL,
                   capture_output=True, check=True)


def bare(args, root):
    """One review of the current Spec, started by `state`; its end puts the
    investigation in escalation (scripts/investigation_states.py). It sends the
    agent nothing: the Supervisor's watcher does."""
    import investigation_states as states
    directory = run_path(root, args.name)
    with accepting_bare(directory):
        status = read_json(directory / "status.json")
        pid = os.getpid()
        if status.get("bare_pid") != pid:
            if bare_running(status):
                raise Refused(f"bare check of {args.name} is already running")
            # Run by hand: `state` has asked for no watcher to send the result.
            states.hand_over_watch(root, args.name)
            if os.getpgrp() == pid:
                # A detached child can start even if `state` was interrupted
                # before recording the new process group.
                status["bare_group"] = pid
            else:
                status.pop("bare_group", None)
            status.update(state="checking", bare_pid=pid)
            write_json(directory / "status.json", status)
    content = states.review_text(root, args.name, status)
    record, findings = bare_check(directory, status["spec"], content)
    record["spec_sha256"] = hashlib.sha256(content).hexdigest()
    checked = record.pop("checked", [])
    # What the history keeps for the next review and `checking`, not the status.
    compared = {key: record.pop(key) for key in ("given_sha256", "aim") if key in record}
    if record["state"] == "completed":
        # Keep an archive of delivered findings outside the review input; its
        # entries are also what tells which text a completed review read.
        history_path = directory / "bare-history.json"
        history = read_json(history_path) if history_path.exists() else []
        write_json(history_path, [*history, {"run": len(history) + 1, "findings": findings, "checked": checked,
                                             "spec_sha256": record["spec_sha256"], **compared}])
    if "herdr" in status:
        states.after_review(root, directory, args.name, record, findings)
        status = read_json(directory / "status.json")
        publish_report_for(directory, root, args.name, status, findings)
    else:
        with investigation_lock.locked(directory):
            status = read_json(directory / "status.json")
            status["bare"] = record
            status["state"] = "completed" if record["state"] == "completed" else "idle"
            write_json(directory / "status.json", status)
    return {"bare": status["bare"], "findings": findings}


def tell(args, root):
    """Deliver the main session's TEXT to the investigation's agent, prefixed
    `[main session] `. It does not wait for the agent to be free, and one
    sending to the agent excludes every other."""
    status = read_json(run_path(root, args.name) / "status.json")
    herdr = status.get("herdr") or {}
    if not herdr.get("ledger"):
        raise Refused(f"investigation {args.name} records no agent ledger")
    env = {**os.environ, "HERDR_ENV": "1"}
    sys.path.insert(0, str(HERDR_OPS))
    import _turn
    with _turn.sending(root, args.name) as lock:
        if herdr.get("attempt_id"):
            bind_session(herdr["ledger"], herdr["attempt_id"])
        result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", args.name,
                                 "--created-file", herdr["ledger"], "--text", "[main session] " + args.text],
                                cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env,
                                pass_fds=(lock,))
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")
    return {"name": args.name, "delivered": True}


def report(args, root):
    """The newest summary `bare` published after a check, read from the
    published file; no workers script runs, so nothing waits or is sealed."""
    status = read_json(run_path(root, args.name) / "status.json")
    path = (status.get("herdr") or {}).get("report")
    if not path or not Path(path).is_file():
        return {"name": args.name, "report": None, "note": "no bare-check summary is published yet"}
    return {"name": args.name, "report": Path(path).read_text(encoding="utf-8")}


def lane_agent():
    sys.path.insert(0, str(ROOT / "harness/farm"))
    import lane_agent as module
    return module


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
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
    command("links")
    command("tell").add_argument("--text", required=True)
    command("report")
    p = command("state")
    p.add_argument("state", choices=("escalation", "checking", "approved", "stopped", "settled"))
    # Taken, so that the refusal of `approved` can say what holds now.
    p.add_argument("--words", metavar="TEXT", help=argparse.SUPPRESS)
    p.add_argument("--summary", metavar="TEXT")
    p = command("follow-up")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", metavar="TEXT")
    group.add_argument("--remove", metavar="ID")
    p = command("amend")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--words", metavar="TEXT", required=True)
    command("accept").add_argument("--words", metavar="TEXT", required=True)
    command("lane-tests")
    command("bare")
    # The Supervisor's own steps.
    command("watch")
    command("opened").add_argument("--lane", required=True)
    for name in ("item", "run-tests"):
        p = subs.add_parser(name, add_help=False)
        p.add_argument("--lane", required=True)
        p.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        # The investigation's records live in the main checkout, which `state`
        # and `bare` find from any worktree of the repository too.
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        failed = False
        if args.mode == "start":
            result = start(args, root)
        elif args.mode == "spin-off":
            result = spin_off(args, root)
        elif args.mode in ("link", "links"):
            import investigation_links
            result = getattr(investigation_links, args.mode)(args, root)
        elif args.mode == "state":
            result = state(args, root)
        elif args.mode == "tell":
            result = tell(args, root)
        elif args.mode == "report":
            result = report(args, root)
        elif args.mode in ("follow-up", "watch"):
            import investigation_states
            result = (investigation_states.follow_up if args.mode == "follow-up"
                      else investigation_states.watch)(args, root)
        elif args.mode in ("amend", "accept", "lane-tests", "run-tests", "opened", "item"):
            result = getattr(lane_agent(), args.mode.replace("-", "_"))(args, root)
        else:
            result = bare(args, root)
            failed = result["bare"]["state"] == "failed"
        print(json.dumps(result, ensure_ascii=False))
        return int(failed)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ERROR investigation refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
