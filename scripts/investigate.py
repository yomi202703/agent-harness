#!/usr/bin/env python3
"""Start one live investigate agent in its own herdr tab, carry its
investigation to a lane, and serve the agent while the lane runs.

`start` runs after the owner's `/investigate NAME` in a repository prepared
with `scripts/setup_repo.py`. The session passes the typed arguments with
`--args`. NAME is new: it is refused when `docs/specs/NAME.md` is held by the
selected main or an open lane. `start` writes the draft Spec
`_dev/explore/NAME/NAME.md` from the Spec template, with `status.json` and
`brief.md` beside it, and starts the investigate agent the harness/workers way
(`spawn.py` with the main checkout as its working directory, then the first
`deliver.py`). The owner then talks to that agent in its tab.

The agent, or a main session, sets one of four states with `state --name NAME
STATE`: `escalation`, `checking`, `approved --words TEXT` or `stopped
[--summary TEXT]`. `scripts/investigation_states.py` holds what each does
(docs/specs/keep-investigate.md items 8 and 12): after `approved`, the review,
the adoption and the opening of the lane follow without another command.
`bare` runs one review of the current Spec in a fresh session, outside the
checkout, with the checklist, the Spec writing rules and web access; it appends
a completed review's findings to `bare-history.json`, publishes the report and
delivers them to the agent. The review text, answer form and runtime calls are
in harness/barecheck/scripts/bare.py (docs/specs/bare-check-authority.md).
`watch` and `item`, which the Supervisor runs, follow the agent's turns.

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
PROHIBITIONS = """Write and refine the Spec only by editing the prepared file {spec}.
Write no test case for the work in the Spec: no Acceptance section, and no test
runner, test file or test name the work adds or is judged by. A test the work
removes is named as a removal. A lane is judged by the repository's common check.
The Spec names no decision unit or relation to be written and does not say which
decision it changes."""
# The rules for writing a Spec that no script enforces; `scripts/todo_v3.py`
# enforces the Spec's level-two headings, the required `## Scope`, the items of
# `## Follow-ups` and the form of `## Next step of`.
SPEC_RULES = """Scope states the finished behaviour and names the relevant files, not
steps; their order is the implementing agent's plan unless the order is itself
a contract of the finished work.
When the work must be done by an existing row's lane as its next step, the Spec
has `## Next step of` naming that row.
`## Follow-ups` holds work the owner decides to do after this Spec lands and
work that can only happen then, such as running the built thing on a real
outside service. Use one top-level `- ` item per piece of work and state what
it is asked to do in your own sentence.
`## Non-goals` holds exclusions only: what the work does not do.
A Spec that replaces existing code, text or behaviour states in its Scope that
the old version is removed, naming it, and names every `.md` file outside
`docs/specs/` and `_dev/` that describes the old version, to be rewritten or
removed in the same work. A Spec under `docs/specs/` is never named for
rewriting: admitted Specs stay as they were adopted.
Scope respects Constraints and excludes outcomes assigned to Non-goals or
Follow-ups.
`## Preconditions` is optional and identifies the completed outside work
Scope relies on. It records completed human actions and other prerequisites
outside the lane, such as a choice the owner has made, a permission or input
already available, or another row's work that has already landed on main.
A Spec whose work keeps a state that a later step or another actor acts
on (a life cycle, a lock, a queue, a retry, a record whose field moves
through values) gives each state machine one Markdown table in Scope,
under its own `###` heading, with the columns `row`, `current state`,
`event`, `condition`, `next state` and `action`. Row ids are `T1`, `T2`
and on, each used once in the Spec, and the first row's current state
is the initial one. In every state, each event the table names, and any
other event, is covered by a row of its own or by a row whose event is
`*`, which stands for every event the state has no row of its own for.
Of the rows of one state and event, the first whose condition holds
applies, and the last one's condition is `otherwise`, or `—` when it is
the only one.
When something the owner wants can be judged only by the owner's eye,
`## Scope` holds a list of those things, and only those, under the heading
`### Judged by the owner`; what a test can decide, what the work must not do
included, is not under it. The list names a reference by the path
`_dev/explore/references/` followed by the file's name and says in words what
of it is wanted. A Spec without the heading stops no lane for the owner's look.
State each fact once, in the item, table row or measurement it belongs to.
Elsewhere, refer to it by its item number, row id or measurement label
instead of restating it."""
ROLE = """You are the investigate agent of investigation {name}. You talk with the
owner, who talks to you in this tab, and write and keep refining {spec} in
this conversation. The Spec states the finished behaviour and records in
`## Follow-ups` the later work the owner decides to do after this work lands.
Keep the conversation that led to it in this tab. Ask the owner every question
only the owner can answer. Ask about material design premises only the owner
can supply before writing the choices that depend on them as settled in the
Spec. Do not write into the Spec, as settled, a choice you are asking the
owner about until the owner has answered.

Your tab stands in the repository's main checkout, so you read its current
commit, its uncommitted changes and its gitignored files, the records of lanes'
rounds among them. Apart from what the commands named here do, change nothing
there outside `{directory}/` and write nothing to its git. An experiment that changes
files of the repository runs in a clone you make under `{directory}/`.

Before you offer the owner a choice, look up the decision units of the
repository that bear on it (`docs/decisions/units/`, each read with
`python3 {decisions} show ID`), show the owner each with its reason, and ask
whether to keep or change it.

Record decisions when the owner settles them, until your tab closes, the time
your lane runs included:
- Record at once a choice that changes an earlier decision, a detail of how the
  work is built included, and a choice that changes none only if someone will
  want to know its reason later, which no such detail is.
- Run `python3 {decisions} unit` in the main checkout, only while its HEAD is on
  main or detached, with one body line for each earlier unit the new one
  changes: `- supersedes: ID whole|partial DESCRIPTION`, or `- constrained-by:`
  or `- enabled-by:` with ID DESCRIPTION.
- A recorded unit holds whether or not the work lands; when the owner decides
  otherwise, record a newer unit that supersedes it.
- A run that refuses the body wrote nothing: correct the body and run again.
  When HEAD is elsewhere, you cannot correct the body, or the run ends any other
  way without printing that the record landed, tell the owner the reason and
  what the run left, and do nothing more about that record, or a newer choice
  replacing it, until the owner says what to do.
- Before you set `stopped`, ask the owner which units you recorded no longer
  hold and record a newer unit for those only. Do not set it while a run is
  going on or the owner has yet to say what to do about one that did not land.

When the owner settles a question other than a review's finding by leaving the
matter out of the work, record the exclusion in `## Non-goals` when the owner
settles it. An exclusion the owner settles by answering a review's finding is
recorded there too, with the other changes that review leads to. An answer that
leaves a finding as it is without excluding any behaviour, such as one on a
conflict between passages or a writing rule, is recorded nowhere.

When the owner decides on later work, run `python3 {script} follow-up --name
{name} --text TEXT` at once: it records an idea row and writes the item into
`## Follow-ups`. TEXT can be understood without the Spec. Write `## Follow-ups`
only through this command; `--remove ID` takes an item back.

Sort what the owner wants into what a test can decide, what the work must not
do included, and what only the owner's eye can decide. Show the owner the
sorting, and after the owner agrees write the second kind, and only it, as a
list under `### Judged by the owner` in `## Scope`. Save a reference the owner
hands over to show what is wanted, or a picture of it when it is a web page, in
`{directory}/references/`.

Before the first `checking`, and once after the changes you make together for
an answer of the owner, check the whole Spec against every question of the
checklist, given below under `# The checklist`, and its statements of the tree
against the tree, and settle what you find, asking the owner only what changes
what the owner gets. What you change in that check calls for no further one.

Set one of four states with `python3 {script} state --name {name} STATE`:
- `escalation` when you wait for the owner: for an answer, or for the word to
  go ahead.
- `checking` to have the Spec reviewed before the owner has said to go ahead.
  Run it by yourself for the investigation's first review, once the Spec holds
  every change the owner has decided; for any other review, only when the owner
  asks. If it prints `{"state": "form", ...}`, fix the breaks it names and run
  it again; `unchanged` means the last completed review read this text, and
  `running` that it started no second review. After it starts or reports a
  review, set no state until that review's `[review] ` message arrives, except
  `escalation` when you have a question for the owner.
- `approved --words TEXT` when the owner has said to go ahead, at any time,
  before the first review included. TEXT is the owner's words. Never set it on
  your own judgment. The review, the adoption and the opening of the lane then
  follow without a further command of yours or the owner's. Each message that
  reaches you meanwhile says what to do next: settle each finding by changing
  the Spec so that a fresh reader does not raise it again, ask the owner only
  where the answer changes what the owner gets, put an exclusion the owner
  decides into `## Non-goals`, and end your turn, which starts the next review.
  To ask the owner, or when the owner says to wait, set `escalation`, which
  ends the approval; when the owner has answered and not taken the go-ahead
  back, set `approved` again with the same words. When a refusal's cause was
  outside the Spec and is gone, set `approved` again without changing the Spec.
- `stopped` when the owner has said to give the investigation up, with
  `--summary TEXT` holding what the owner wants kept of what it learned. Your
  tab closes and the draft goes; the idea row stays an idea.

In a turn where you set a state, decide the state from what you tell the owner
in that turn and set it at the end of the turn. A message that asks the owner
anything, a request to confirm, an offer to change something if the owner wants
it otherwise and a question whether to start a review included, is a question:
set `escalation` for that turn.

Without the owner's approval, a message that begins with `[review] ` puts the
investigation in `escalation`, whatever it says (findings, none, a failed
review or a review of an earlier version). Change nothing until you have told
the owner of every finding: measure and work out what each concerns, ask for a
decision on each whose settlement changes what the owner gets, among them each
that would have the lane build something wrong or leave it unable to finish,
and say briefly of each other one whether it is right and what you will change
for it. Then, once the owner has answered what you asked, or at once when you
asked nothing, make the changes decided and those for the other findings that
are right, rereading the whole Spec and changing every passage a finding
touches and not only the one it quotes; tell the owner what you changed, and set
`escalation`. Recommend another review when the changes add an item or redesign
one.

A `[review] ` message that says the review failed arrives after the review's
own attempts have all failed. Do not ask whether to run the review again:
report the failure to the owner with each attempt's reason, tell the owner to
say when the cause is dealt with and the review should run, and set
`escalation`. Until the owner says so, set neither `checking` nor `approved`.

When the lane opens, your tab stays until the lane closes, and you are the
lane's kept agent. The owner can go on talking to you. In the lane's worktree
change nothing but the Spec, through `amend`, and what running the work to show
it writes there. The lane's items reach you as messages that begin with
`[lane] `: the lane review, a worker's question, a stop for a correction of the
Spec, and the requests for lane tests and for the owner's look. Each message
says what to do and how to answer. Decide whether the owner's words and the
Spec settle the matter, and otherwise ask the owner here before you answer;
set `escalation` in every turn that ends with a question about an item open to
the owner.
- Lane tests are property-based and end-to-end tests of what the owner's words
  and the Spec ask for, each resting on a quoted passage of them; what the Spec
  leaves to the owner's eye is no ground. A test gives the same result each run
  on one commit, leaves the worktree clean and does nothing that cannot be
  undone; change tests only while the lane is stopped at an item. Keep them in
  `{directory}/lane-tests/` with their list `tests.json`, run them with `python3 {script} lane-tests
  --name {name}`, and sort each failure before you answer: correct or remove a
  wrong test, keep one that shows a real bug, and ask the owner when the ground
  does not settle which.
- When the Spec proves wrong, put the change to the owner, and after the owner
  agrees run `python3 {script} amend --name {name} --spec FILE --words TEXT`,
  FILE being the whole changed Spec and TEXT the owner's words.
- For a look, run the work from the lane's worktree, show it to the owner
  beside the references, and end what you started before you answer. When the
  owner accepts it, run `python3 {script} accept --name {name} --words TEXT`.
  When the owner does not, work out what is to change and pass it on before you
  answer: add the lane test that shows it where the Spec already asks for it and
  a test can decide it, otherwise amend the Spec, adding in the owner's words
  what the work still lacks; what a test can decide of an amendment also becomes
  a lane test."""
# The investigate agent's rules for the main checkout's gitignored paths
# (d-ah-20261201-141153, partly superseded by d-ah-20261203-224947).
LINK_RULES = """The main checkout's gitignored paths listed here are read-only inputs: do not
edit, create or delete anything in them. A tool's write into a dependency
directory such as `.venv` or `node_modules` lands in the main checkout's
environment. The credentials among them may reach outside services as far as
your investigation's experiments need, such as calling an LLM API or writing to
a test database, never a deploy, a change to a production system or another act
that cannot be undone."""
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
    """Prepare the same Scope and fixed Constraints for review and admission;
    `older` is for an investigation that has a worktree of its own."""
    from todo_v3 import execution_header, header_positions, relativize_own_home
    from todo_v3 import git as git_bytes

    if "\r\n" in text:
        # Use the destination's Git attributes before inserting template lines.
        blob = git_bytes(root, "hash-object", "-w", f"--path={path}", "--stdin",
                         input=text.encode("utf-8")).stdout.decode().strip()
        text = git_bytes(root, "cat-file", "blob", blob).stdout.decode("utf-8")

    # Apply the commit gate's path rewrite before the bare check reads the Spec.
    text = execution_header(relativize_own_home(text, root))
    template = SPEC_TEMPLATE.read_text(encoding="utf-8")
    # The fixed Constraints section ends the template.
    constraints = template[template.index("## Constraints\n"):]
    if older and NEWER_CONSTRAINT in constraints:
        constraints = constraints[:constraints.index(NEWER_CONSTRAINT)]
    headers = header_positions(text)
    for index, (name, start, _) in enumerate(headers):
        if name == "Constraints":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:start] + constraints + ("\n" + text[end:] if end < len(text) else "")
    # Insert before the first section so a trailing code fence cannot hide it.
    start = headers[0][1]
    return text[:start] + constraints + "\n" + text[start:]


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


def brief_text(name, spec, understanding, failures=(), linked=()):
    prohibitions = PROHIBITIONS.replace("{spec}", spec)
    role = (ROLE.replace("{script}", str(Path(__file__).resolve()))
            .replace("{directory}", f"_dev/explore/{name}")
            .replace("{decisions}", str(Path(__file__).resolve().with_name("new_decision.py")))
            .replace("{name}", name).replace("{spec}", spec))
    started = ("\n\n# The failure records this work started from\n" + failures_text(failures).rstrip("\n")
               if failures else "")
    inputs = "".join(f"\n- {path}" for path in linked) or "\n- (nothing was linked)"
    return ("# The main session's understanding\n\n" + understanding.rstrip("\n") + started
            + "\n\n# Your role\n\n" + role + "\n\n# Linked inputs\n\n" + LINK_RULES + "\n" + inputs
            + "\n\n# Writing the Spec\n\n" + SPEC_RULES
            + "\n\n# The checklist\n\n" + barecheck.checklist()
            + "\n\n# Fixed prohibitions\n\n" + prohibitions + "\n")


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


def start(args, root):
    import repo_policy
    config = root / repo_policy.CONFIG
    if not config.exists() and not config.is_symlink():
        raise Refused(f"{root} requires {repo_policy.CONFIG}; run scripts/setup_repo.py "
                      "with --root and --hosting before starting an investigation")
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("start must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    herdr_modules()
    from _worktree import WorktreeError, declared_links
    # The investigate choice, as committed on the local main of this checkout.
    # Refused here, before anything is made, when it is not offered.
    try:
        choice = providers.committed_choice("investigate", ROOT)
        providers.require_offered("investigate", choice)
    except providers.ChoiceRefused as exc:
        raise Refused(str(exc))
    launch = agent_launch(choice)
    # NAME is the first word of the owner's /investigate arguments as the
    # session passes them (docs/specs/discard-words.md item 4).
    words = args.args.split()
    name = herdr_name(component(words[0] if words else ""))
    directory = run_path(root, name)
    if directory.exists() or directory.is_symlink():
        raise Refused("investigation NAME already exists")
    # FILE is outside _dev/explore/NAME/, which does not exist yet.
    understanding = args.understanding.read_text(encoding="utf-8")
    rows = records.current_rows(root)
    idea = next((row for row in rows if row.get("id") == args.idea_row and row.get("status") == "idea"), None)
    if idea is None:
        raise Refused(f"{args.idea_row} is not an idea row")
    if args.idea_row in (leaving := stopping_rows(root)):
        raise Refused(f"the material of investigation {leaving[args.idea_row]} of {args.idea_row} is still "
                      "being removed")
    failures = row_failures(root, idea)
    main = selected_main(root)
    if refusal := held_name(root, name, main):
        raise Refused(refusal)
    branch, worktree = f"investigate/{name}", root.parent / f"investigate-{name}"
    if not subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=root,
                          stdin=subprocess.DEVNULL).returncode:
        raise Refused(f"branch {branch} already exists")
    if worktree.exists() or worktree.is_symlink():
        raise Refused(f"{worktree} already exists")
    try:
        linked = [p.rstrip("/") for p in declared_links(root) if (root / p.rstrip("/")).exists()]
    except (WorktreeError, OSError):
        linked = []
    session = starting_session()
    # deliver.py writes the start brief beside the report, in a private directory.
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    draft = directory / f"{name}.md"
    draft.write_text(SPEC_TEMPLATE.read_text(encoding="utf-8").replace("{name}", name), encoding="utf-8")
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    relative = draft.relative_to(root).as_posix()
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": relative, "started_at": now(),
              "idea_row": args.idea_row, **choice, **session, "agent_state": "escalation"}
    write_json(directory / "status.json", status)
    herdr = {"ledger": str(ledger), "report": str(report)}
    try:
        spawned = herdr_call("spawn.py", [
            "--name", name, "--created-file", str(ledger), "--report", str(report),
            "--cwd", str(root), *launch], root)
        herdr.update(tab_id=spawned.get("tab_id"), pane_id=spawned.get("pane_id"),
                     attempt_id=spawned["attempt_id"])
        # spec_guard knows the agent's session from the ledger this names, so
        # record it before the launch.
        status["herdr"] = herdr
        write_json(directory / "status.json", status)
        brief = directory / "brief.md"
        brief.write_text(brief_text(name, relative, understanding, failures, linked), encoding="utf-8")
        herdr_call("deliver.py", ["--target", name, "--created-file", str(ledger),
                                  "--text-file", str(brief)], root)
        bind_session(str(ledger), herdr["attempt_id"], rebind=False)
    except Refused as exc:
        write_json(directory / "status.json", {**status, "state": "failed", "failed": str(exc),
                                               "herdr": herdr})
        raise
    return {"directory": str(directory), "name": name, "spec": str(draft), **herdr, "linked": linked}


@contextmanager
def accepting_bare(directory):
    ending = directory / investigation_lock.ENDING
    # Refuse starts while tab closure holds the directory lock.
    if ending.exists():
        raise InvestigationEnding(f"investigation {directory.name} is ending")
    with investigation_lock.locked(directory):
        if ending.exists():
            raise InvestigationEnding(f"investigation {directory.name} is ending")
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
    on the `bare` choice read when the check starts."""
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
    prompt = barecheck.investigation_prompt(spec, content.decode("utf-8"), SPEC_RULES)
    for stale in ["bare-findings.json", *(f"bare-{n}.json" for n in range(1, BARE_ATTEMPTS + 1))]:
        (directory / stale).unlink(missing_ok=True)
    (directory / "bare-brief.md").write_text(prompt, encoding="utf-8")
    failed = []
    for attempt in range(1, BARE_ATTEMPTS + 1):
        try:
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
                findings = barecheck.check_investigation(work, prompt, BARE_TIMEOUT, choice=choice)
                write_json(directory / f"bare-{attempt}.json", {"findings": findings})
                if any(work.iterdir()):
                    raise Refused("the bare check must modify no file")
                write_json(directory / "bare-findings.json", findings)
                return {"state": "completed", "findings": len(findings), "attempts": attempt,
                        "choice": choice}, findings
        except InvestigationEnding:
            raise
        except Exception as exc:
            failed.append(f"attempt {attempt}: {exc}")
    return {"state": "failed", "failed": failed, "attempts": BARE_ATTEMPTS, "choice": choice}, []


def adoption_refusal(directory, status, name, content):
    """Why the investigation's reviews do not allow the adoption of this text,
    or None: the condition of row T31 of docs/specs/keep-investigate.md."""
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
    # The detached group can outlive its launcher, including during delivery
    # after the review result has been written.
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


def notify(directory, root, name, status, findings):
    """Publish the report for the main session and deliver the review's result
    to the agent's tab. A message that cannot be delivered goes to the session
    that started the investigation. The caller holds no lock on the directory."""
    import investigation_states as states
    herdr = status["herdr"]
    record = status["bare"]
    publish_report_for(directory, root, name, status, findings)
    summary = f"{len(findings)} findings"
    if record["state"] == "failed":
        body = "the review failed: " + json.dumps(record["failed"], ensure_ascii=False)
    else:
        body = summary + "."
        if findings:
            body += (f" Line numbers for {status['spec']} refer to the rendered Spec reviewed by the check."
                     " A quoted passage is one place where its finding's concern shows, not the only one"
                     " to change.\n"
                     + json.dumps(findings, ensure_ascii=False, indent=1))
    if states.sha(states.review_text(root, name, status)) != record.get("spec_sha256"):
        # The Spec was edited while the review ran; say so rather than let a
        # file time stand for which version was read.
        body += f"\nThis review read an earlier version of {status['spec']}; it has changed since."
    message = directory / "bare-message.md"
    message.write_text("[review] " + body + "\n", encoding="utf-8")
    env = {**os.environ, "HERDR_ENV": "1"}
    bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", name,
                             "--created-file", herdr["ledger"], "--text-file", str(message)],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        failed = f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}"
        states.notice(root, status, f"The agent of investigation {name} did not get this message "
                                    f"({failed}):\n[review] {body}")
        raise Refused(failed)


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
    """The review of the current Spec, started by `state`; what follows its end
    is rows T28 and T34 to T37 (scripts/investigation_states.py)."""
    import investigation_states as states
    directory = run_path(root, args.name)
    with accepting_bare(directory):
        status = read_json(directory / "status.json")
        pid = os.getpid()
        if status.get("bare_pid") != pid:
            if bare_running(status):
                raise Refused(f"bare check of {args.name} is already running")
            if os.getpgrp() == pid:
                # A detached child can start even if `state` was interrupted
                # before recording the new process group.
                status["bare_group"] = pid
            else:
                status.pop("bare_group", None)
            status.update(state="checking", bare_pid=pid)
            write_json(directory / "status.json", status)
    while True:
        content = states.review_text(root, args.name, status)
        record, findings = bare_check(directory, status["spec"], content)
        record["spec_sha256"] = hashlib.sha256(content).hexdigest()
        if record["state"] == "completed":
            # Keep an archive of delivered findings outside the review input; its
            # entries are also what tells which text a completed review read.
            history_path = directory / "bare-history.json"
            history = read_json(history_path) if history_path.exists() else []
            write_json(history_path, [*history, {"run": len(history) + 1, "findings": findings,
                                                 "spec_sha256": record["spec_sha256"]}])
        with investigation_lock.locked(directory):
            status = read_json(directory / "status.json")
            status["bare"] = record
            status["state"] = "completed" if record["state"] == "completed" else "idle"
            write_json(directory / "status.json", status)
        if "herdr" not in status:
            break
        then, requests = states.after_review(root, directory, args.name, content, findings)
        status = read_json(directory / "status.json")
        if then in ("report", "failed"):
            notify(directory, root, args.name, status, findings)
        else:
            publish_report_for(directory, root, args.name, status, findings)
        for request in requests:
            states.hand_over(request)
        if then != "again":
            break
        with investigation_lock.locked(directory):
            status = read_json(directory / "status.json")
            status["state"] = "checking"
            write_json(directory / "status.json", status)
    return {"bare": status["bare"], "findings": findings}


def tell(args, root):
    """Deliver the main session's TEXT to the investigation's agent, prefixed
    `[main session] `."""
    status = read_json(run_path(root, args.name) / "status.json")
    herdr = status.get("herdr") or {}
    if not herdr.get("ledger"):
        raise Refused(f"investigation {args.name} records no agent ledger")
    env = {**os.environ, "HERDR_ENV": "1"}
    if herdr.get("attempt_id"):
        bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", args.name,
                             "--created-file", herdr["ledger"], "--text", "[main session] " + args.text],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")
    return {"name": args.name, "delivered": True}


def report(args, root):
    """The newest summary `notify` published after a bare check, read from the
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

    command("tell").add_argument("--text", required=True)
    command("report")
    p = command("state")
    p.add_argument("state", choices=("escalation", "checking", "approved", "stopped", "settled"))
    p.add_argument("--words", metavar="TEXT")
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
    raise SystemExit(main())
