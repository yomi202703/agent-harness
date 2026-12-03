#!/usr/bin/env python3
"""Start one live investigate agent in its own herdr tab, and run its review.

`start` runs after the owner's `/investigate NAME` in a repository prepared
with `scripts/setup_repo.py`. The session passes the typed arguments with
`--args`. The repository's setting selects local main or freshly fetched
GitHub or Bitbucket main. It creates branch `investigate/NAME` at that commit
in the worktree `investigate-NAME` beside the main checkout, links the main
checkout's declared or default gitignored paths into it (harness/workers
`_worktree.py` `link_untracked`),
seeds a new `docs/specs/NAME.md` from the Spec template there, writes
`_dev/explore/NAME/status.json` and `brief.md` in the main checkout, and starts the investigate agent the
harness/workers way (`spawn.py` with that worktree as its working directory, then
the first `deliver.py`) (docs/specs/branch-lanes.md item 1). The owner then
talks to that agent in its tab; the agent edits the Spec in its worktree.
The agent's part is to set a state: `state --name NAME escalation` when it has
a question for the owner, which records `agent_state` in `status.json` and
starts nothing; `state --name NAME settled` when it has none, which records
`agent_state` and starts nothing once a review has completed and none is
running, and otherwise refuses, naming the next step (wait for a running
review's message; with none completed, report a failed one to the owner, else
run `checking`); and `state --name NAME checking` when a refused `settled`
names it or the owner asks for a review, which starts `bare` in the background
unless the Spec breaks the form (`form`), the Spec is the one the last
completed review read (`unchanged`) or a review is running (`running`)
(docs/specs/bare-redundancy.md, docs/specs/formal-spec.md). `bare` runs one
review of the current Spec in a fresh session, outside the checkout, with the
checklist, the Spec writing rules and web access. It records the latest result
in `status.json` (docs/specs/investigate-session.md), appends a completed
review's findings to `bare-history.json`, publishes the report and delivers
the findings to the agent's tab, which puts the investigation in `escalation`.
The review text, answer form and runtime
calls are in harness/barecheck/scripts/bare.py (docs/specs/bare-check-authority.md).

`adopt` runs in the main session after the owner's `/adopt NAME`, whose
arguments as typed the session passes with `--args`: it refuses unless a review
has completed and none is running, which it tells from the investigation's
`status.json` and `bare-history.json`, and otherwise hands the Supervisor one
adoption request (docs/specs/farm-rebuild.md item 3). The Supervisor merges the
selected main into `investigate/NAME`, admits there with `todo_v3.py admit` the
investigation's Spec as it stands after a completed review, so the admission
is committed on that branch, closes the agent's tab and opens the row's lane
from that branch (docs/specs/branch-lanes.md items 3 and 4); no records PR
lands. Every investigation starts from an idea row (`--idea-row ID`), and the
adoption admits the Spec into that row.

`tell --name NAME --text TEXT` delivers TEXT, prefixed `[main session] `, to
the investigation's agent, and `report --name NAME` prints the newest review
summary published for it, or says none is published yet; both use the ledger
in `_dev/explore/NAME/status.json`. Only `adopt` closes the agent's tab
(docs/specs/skill-to-harness.md).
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
removes is named as a removal. A lane is judged by the repository's common check."""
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

Before you offer the owner a choice, look up the decision units of the
repository that bear on it (`docs/decisions/units/`, each read with
`python3 {decisions} show ID`), show the owner each with its reason, and ask
whether to keep or change it.

When the owner settles a question other than a review's finding by leaving the
matter out of the work, record the exclusion in `## Non-goals` when the owner
settles it. An exclusion the owner settles by answering a review's finding is
recorded there too, with the other changes that review leads to. An answer that
leaves a finding as it is without excluding any behaviour, such as one on a
conflict between passages or a writing rule, is recorded nowhere.

Before the first `checking`, and once after the changes you make together for
an answer of the owner, check the whole Spec against every question of the
checklist, given below under `# The checklist`, and its statements of the tree
against the tree, and settle what you find, asking the owner only what changes
what the owner gets. What you change in that check calls for no further one.

Set one of three states with `python3 {script} state --name {name} STATE`:
- `escalation` when you have a question for the owner.
- `settled` first whenever you have none, whether or not you have edited the
  Spec, except while you wait for a running review's `[review] ` message, after
  a failed review until the owner's word, both below, and when the owner asks
  for a review. It
  prints `{"state": "settled"}` and starts nothing, or refuses with `ERROR
  investigation refused: ...` and names the next step: wait for a running
  review's message; report a failed review to the owner and set `escalation`;
  or run `checking`.
- `checking` when a refused `settled` names it, or when the owner asks for a
  review, then directly, without `settled`. Run it by yourself only for the
  investigation's first review, or when `settled` names it; for any other
  review, only when the owner asks. If it prints `{"state": "running"}`, it
  started no second review. If it prints `{"state": "unchanged"}`, the last
  completed review read the current Spec, so run `settled` again. After
  `checking` starts a review or reports one running, set no state until that
  review's `[review] ` message arrives, except `escalation` when you have a
  question for the owner. If it prints `{"state": "form"}`, fix the breaks it
  names, then try `settled` again, or run `checking` again when the owner asked
  for the review; ask the owner and set `escalation` only when a fix needs the
  owner's decision.

Starting the first review is not a question for the owner: once the Spec holds
every change the owner has decided, try `settled` as above without asking the
owner anything. While a review runs, wait for its message.

In a turn where you set a state, decide the state from what you tell the owner
in that turn and set it at the end of the turn. When `settled` is refused and
you run `checking`, the only text after that last state command is one line
telling the owner that no review had completed and what `checking` printed:
that a review has started or that one is already running. A message that asks
the owner anything, a request to confirm, an offer to change something if the
owner wants it otherwise and a question whether to start a review included, is
a question: set `escalation` for that turn. Recommending another review, below,
is not such a question.

A message that begins with `[review] ` puts the investigation in `escalation`,
whatever it says (findings, none, a failed review or a review of an earlier
version). After a review, change nothing until you have told the owner of every
finding: measure and work out what each concerns, ask for a decision on each
whose settlement changes what the owner gets, among them each that would have
the lane build something wrong or leave it unable to finish, and say briefly of
each other one whether it is right and what you will change for it. Then, once
the owner has answered what you asked, or at once when you asked nothing, make
the changes decided and those for the other findings that are right, rereading
the whole Spec and changing every passage a finding touches and not only the
one it quotes; tell the owner what you changed, and set `settled`. Recommend
another review when the changes add an item or redesign one.

A `[review] ` message that says the review failed arrives after the review's
own attempts have all failed. Do not ask whether to run the review again:
report the failure to the owner with each attempt's reason, tell the owner to
say when the cause is dealt with and the review should run, and set
`escalation`. When the owner says to run it, run `checking` directly, without
`settled`. When an earlier review completed, also tell the owner, with the
failure, that the Spec can be adopted without this one, and set `settled` when
the owner wants it not run again. Until the owner says to run it or, after an
earlier completed review, not to, set neither `settled` nor `checking`, the
rule to try `settled` first included, whatever else the owner and you do
meanwhile, Spec edits the owner asks for included; the investigation stays in
`escalation`."""
# The investigate agent's rules for what `start` linked into its worktree
# (d-ah-20261201-141153).
LINK_RULES = """The main checkout's gitignored paths listed here are linked into your worktree.
They are read-only inputs: do not edit, create or delete anything through them. A
tool's write into a linked dependency directory such as `.venv` or
`node_modules` lands in the main checkout's environment. The linked credentials
may reach outside services as far as your investigation's experiments need, such
as calling an LLM API or writing to a test database, never a deploy, a change to
a production system or another act that cannot be undone."""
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


def current_spec(root, name):
    """The draft as written in the investigation worktree."""
    path = spec_path(root, name)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Refused("the investigation Spec must be a regular file")
    return path.read_bytes() if path.exists() else b""


def render_spec(text, root, path):
    """Prepare the same Scope and fixed Constraints for review and admission."""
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
    headers = header_positions(text)
    for index, (name, start, _) in enumerate(headers):
        if name == "Constraints":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:start] + constraints + ("\n" + text[end:] if end < len(text) else "")
    # Insert before the first section so a trailing code fence cannot hide it.
    start = headers[0][1]
    return text[:start] + constraints + "\n" + text[start:]


def review_spec(root, name):
    path = spec_path(root, name).relative_to(root).as_posix()
    return render_spec(current_spec(root, name).decode("utf-8"), root, path).encode("utf-8")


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
    """The investigation's worktree, which `start` recorded in status.json."""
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


def start(args, root):
    import repo_policy
    config = root / repo_policy.CONFIG
    if not config.exists() and not config.is_symlink():
        raise Refused(f"{root} requires {repo_policy.CONFIG}; run scripts/setup_repo.py "
                      "with --root and --hosting before starting an investigation")
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("start must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    herdr_modules()
    from _worktree import WorktreeError, link_untracked
    # The investigate choice, as committed on the local main of this checkout.
    # Refused here, before the worktree and branch, when it is not offered.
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
    failures = row_failures(root, idea)
    # Pin the selected main commit before creating the investigation worktree.
    main = selected_main(root)
    spec = f"docs/specs/{name}.md"
    branch, worktree = f"investigate/{name}", root.parent / f"investigate-{name}"
    git(root, "worktree", "add", "--quiet", "--no-track", "-b", branch, str(worktree), main)
    try:
        links = link_untracked(root, worktree)
    except (WorktreeError, OSError) as exc:
        # A link that cannot be made never stops the start.
        links = {"linked": [], "skipped": [{"path": ".", "reason": str(exc)}]}
    # An existing Spec is refined under its own name (d-ah-20261105-124214).
    current_spec(worktree, name)
    path = spec_path(worktree, name)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SPEC_TEMPLATE.read_text(encoding="utf-8").replace("{name}", name), encoding="utf-8")
    # deliver.py writes the start brief beside the report, in a private directory.
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    status = {"state": "running", "spec": spec, "started_at": now(), "idea_row": args.idea_row,
              "branch": branch, "worktree": str(worktree), **choice,
              "agent_state": "escalation"}
    write_json(directory / "status.json", status)
    herdr = {"ledger": str(ledger), "report": str(report)}
    try:
        spawned = herdr_call("spawn.py", [
            "--name", name, "--created-file", str(ledger), "--report", str(report),
            "--cwd", str(worktree), *launch], root)
        herdr.update(tab_id=spawned.get("tab_id"), pane_id=spawned.get("pane_id"),
                     attempt_id=spawned["attempt_id"])
        # spec_guard lets the agent's pane edit the Spec once status.json names
        # it, so record it before the launch.
        status["herdr"] = herdr
        write_json(directory / "status.json", status)
        brief = directory / "brief.md"
        brief.write_text(brief_text(name, spec, understanding, failures, links["linked"]),
                         encoding="utf-8")
        herdr_call("deliver.py", ["--target", name, "--created-file", str(ledger),
                                  "--text-file", str(brief)], root)
        bind_session(str(ledger), herdr["attempt_id"], rebind=False)
    except Refused as exc:
        write_json(directory / "status.json", {**status, "state": "failed", "failed": str(exc),
                                               "herdr": herdr})
        raise
    return {"directory": str(directory), "name": name, "branch": branch, "worktree": str(worktree), **herdr,
            **links}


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


def review_state(directory, status):
    """What `settled`, `adopt` and `admit` of a new Spec ask of an
    investigation's reviews (docs/specs/formal-spec.md item 4): "running" while
    one runs; otherwise "completed" once `bare-history.json`, to which only a
    completed review appends, holds an entry. With none completed, "failed"
    when the latest review failed, else "none"."""
    if bare_running(status):
        return "running"
    history = directory / "bare-history.json"
    if history.exists() and read_json(history):
        return "completed"
    record = status.get("bare")
    return "failed" if isinstance(record, dict) and record.get("state") == "failed" else "none"


def adoption_refusal(directory, status, name):
    """Why the investigation's reviews do not yet allow its adoption, or None."""
    reviews = review_state(directory, status)
    if reviews == "completed":
        return None
    if reviews == "running":
        return f"a review of investigation {name!r} is running; adopt after it ends"
    return f"no review of investigation {name!r} has completed; adopt after one completes"


def settled_refusal(directory, status):
    """Raise `Refused`, naming the next step, while a review runs or none has
    completed. The caller holds the investigation's lock and has written
    nothing."""
    reviews = review_state(directory, status)
    if reviews == "running":
        raise Refused("a review is running; wait for its `[review] ` message. If that message has"
                      " already arrived, the review's process is still ending: run `settled` again.")
    if reviews == "failed":
        raise Refused("no review has completed and the last one failed; its attempts: "
                      + json.dumps(status["bare"].get("failed"), ensure_ascii=False)
                      + ". Report the failure to the owner with each reason, set `escalation` and"
                        " wait for the owner's word to run the review again.")
    if reviews == "none":
        raise Refused("no review of the Spec has completed; run `checking`, which starts one")


def state(args, root):
    """The investigate agent's state: `escalation` records it and starts
    nothing; `settled` records it and starts nothing when a review has completed
    and none is running, and otherwise refuses; `checking` records it and starts
    the review of the current Spec in the background unless the Spec breaks the
    form, the last completed review read this Spec or one is running."""
    directory = run_path(root, args.name)
    with accepting_bare(directory):
        status = read_json(directory / "status.json")
        if args.state == "settled":
            settled_refusal(directory, status)
        status["agent_state"] = args.state

        def recorded(result):
            write_json(directory / "status.json", status)
            return result

        if args.state in ("escalation", "settled"):
            return recorded({"state": args.state})
        import todo_v3
        worktree = worktree_of(status)
        checked = status.get("bare") or {}
        content = review_spec(worktree, args.name)
        if not any(row.get("spec") == status["spec"] for row in todo_v3.record_rows(worktree)):
            breaks = todo_v3.spec_form_breaks(content.decode("utf-8"))
            if breaks:
                return recorded({"state": "form", "breaks": breaks})
        if (checked.get("state") == "completed"
                and checked.get("spec_sha256") == hashlib.sha256(content).hexdigest()):
            # The review already read this Spec; another run would only redraw its findings.
            return recorded({"state": "unchanged"})
        if bare_running(status):
            # One review at a time: a second would deliver its findings out of
            # order with the first's, on different versions of the Spec.
            return recorded({"state": "running"})
        command = [sys.executable, str(Path(__file__).resolve()), "bare", "--name", args.name]
        with open(directory / "bare.log", "ab") as log:
            process = subprocess.Popen(command,
                                       cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
        status.update(state="checking", idle_at=now(), bare_pid=process.pid, bare_group=process.pid)
        return recorded({"state": "checking"})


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
    """Publish the report for the main session and deliver the findings to the
    agent's tab, which puts the investigation in `escalation`. The caller holds
    no lock on the directory."""
    herdr = status["herdr"]
    record = status["bare"]
    report = Path(herdr["report"])
    summary = f"{len(findings)} findings"
    Path(f"{report}.tmp").write_text(REPORT.replace("{name}", name).replace("{spec}", status["spec"])
                                     .replace("{state}", record["state"])
                                     .replace("{summary}", summary)
                                     .replace("{at}", now()), encoding="utf-8")
    # publish_report.py prints nothing; its exit code is the result.
    subprocess.run([sys.executable, str(HERDR_OPS / "publish_report.py"), "--report", str(report),
                    "--attempt-id", herdr["attempt_id"]], cwd=root, stdin=subprocess.DEVNULL,
                   capture_output=True, check=True)
    if record["state"] == "failed":
        body = "the review failed: " + json.dumps(record["failed"], ensure_ascii=False)
    else:
        body = summary + "."
        if findings:
            body += (f" Line numbers for {status['spec']} refer to the rendered Spec reviewed by the check."
                     " A quoted passage is one place where its finding's concern shows, not the only one"
                     " to change.\n"
                     + json.dumps(findings, ensure_ascii=False, indent=1))
    if hashlib.sha256(review_spec(worktree_of(status), name)).hexdigest() != record.get("spec_sha256"):
        # The Spec (in the investigation's worktree, item 2 of
        # docs/specs/branch-lanes.md) was edited while the review ran; say so rather than let a
        # file time stand for which version was read.
        body += f"\nThis review read an earlier version of {status['spec']}; it has changed since."
    message = directory / "bare-message.md"
    message.write_text("[review] " + body + "\n", encoding="utf-8")
    # Set before the delivery: the agent may answer the message at once, and
    # its own `state` must not be overwritten by this one.
    with investigation_lock.locked(directory):
        current = read_json(directory / "status.json")
        current["agent_state"] = "escalation"
        write_json(directory / "status.json", current)
    env = {**os.environ, "HERDR_ENV": "1"}
    bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", name,
                             "--created-file", herdr["ledger"], "--text-file", str(message)],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")


def bare(args, root):
    """The review of the current Spec, started by `state ... checking`; once one run has
    completed, `settled` and adoption no longer wait for another."""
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
    content = review_spec(worktree_of(status), args.name)
    record, findings = bare_check(directory, status["spec"], content)
    record["spec_sha256"] = hashlib.sha256(content).hexdigest()
    if record["state"] == "completed":
        # Keep an archive of delivered findings outside the review input; its
        # entries are also what tells that a review has completed.
        history_path = directory / "bare-history.json"
        history = read_json(history_path) if history_path.exists() else []
        write_json(history_path, [*history, {"run": len(history) + 1, "findings": findings}])
    with investigation_lock.locked(directory):
        status = read_json(directory / "status.json")
        status["bare"] = record
        status["state"] = "completed" if record["state"] == "completed" else "idle"
        write_json(directory / "status.json", status)
    if "herdr" in status:
        notify(directory, root, args.name, status, findings)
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


def adopt(args, root):
    """Hand the Supervisor one adoption request for the investigation the
    owner's /adopt arguments name; the Spec admitted is the investigation's
    Spec as it stands after a completed review. The refusals that read only the
    investigation's `status.json` and `bare-history.json` are made here, so
    the caller is told in its own shell and nothing is handed over; the
    Supervisor does the rest as steps (harness/farm/adopt.py: it merges the
    selected main into `investigate/NAME`, admits the Spec there, closes the
    agent's tab, then opens the row's lane) and tells the idea row's origin
    session what it decided (docs/specs/farm-rebuild.md item 3)."""
    words = args.args.split()
    name = component(words[0] if words else "")
    directory = run_path(root, name)
    status = read_json(directory / "status.json")
    worktree = worktree_of(status)
    refusal = adoption_refusal(directory, status, name)
    if refusal:
        raise Refused(refusal)
    sys.path.insert(0, str(ROOT))
    from harness.supervisor.store import hand_over, state_directory
    from harness.supervisor.supervisor import ancestors, process_table
    # The admitting session is the one this command runs in: its step of
    # `todo_v3.py admit` runs under the Supervisor, which names that session
    # from this ancestry when the step asks (`identify`).
    caller = [dict(pid=p["pid"], start=p["start"]) for p in ancestors(os.getpid(), process_table())]
    told = hand_over(state_directory(), dict(kind="adopt", repository=str(root), investigation=name,
                                             row=status["idea_row"], args=args.args, worktree=str(worktree),
                                             caller=caller))
    # No row id: the Supervisor admits the row later and names it in its
    # notice (docs/specs/farm-rebuild.md items 3 and 13).
    return {"name": name, "handed_over": told}


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    p = subs.add_parser("start", add_help=False)
    p.add_argument("--understanding", type=Path, required=True)
    # The arguments of the owner's /investigate, as typed.
    p.add_argument("--args", metavar="TEXT", required=True)
    p.add_argument("--idea-row", metavar="ID", required=True)
    p = subs.add_parser("adopt", add_help=False)
    # The arguments of the owner's /adopt, as typed.
    p.add_argument("--args", metavar="TEXT", required=True)
    p = subs.add_parser("tell", add_help=False)
    p.add_argument("--name", required=True)
    p.add_argument("--text", required=True)
    p = subs.add_parser("report", add_help=False)
    p.add_argument("--name", required=True)
    p = subs.add_parser("state", add_help=False)
    p.add_argument("--name", required=True)
    p.add_argument("state", choices=("escalation", "checking", "settled"))
    p = subs.add_parser("bare", add_help=False)
    p.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    try:
        # The investigation's records live in the main checkout, which `state`
        # and `bare` find from the investigation's worktree too
        # (docs/specs/branch-lanes.md item 2).
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        if args.mode == "start":
            result, failed = start(args, root), False
        elif args.mode == "adopt":
            result, failed = adopt(args, root), False
        elif args.mode == "state":
            result, failed = state(args, root), False
        elif args.mode == "tell":
            result, failed = tell(args, root), False
        elif args.mode == "report":
            result, failed = report(args, root), False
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
