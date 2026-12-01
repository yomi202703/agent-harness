#!/usr/bin/env python3
"""Start one live investigate agent in its own herdr tab, and run its bare check.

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
talks to that agent in its tab; the agent edits the Spec in its worktree. The
owner's `/barecheck NAME`, typed in the main session or in the agent's tab,
runs `idle` (skills/barecheck); that only the owner starts a bare check is
stated by the skill, not checked here. The owner's `/investigate NAME yolo`
starts a yolo investigation instead, whose understanding holds a `## Goal`
section and whose agent runs `idle` itself until a bare check finds nothing
(docs/specs/yolomode.md).
`idle` starts `bare` in the background. It runs one review of the current Spec
in a fresh session, outside the checkout, with the Spec writing rules and web
sources. It records the latest result in
`status.json` for `/adopt` (docs/specs/investigate-session.md), appends the
delivered findings to `bare-history.json`, publishes the report and delivers
the findings to the agent's tab. The check text, answer form and runtime
calls are in skills/barecheck/scripts/bare.py (docs/specs/bare-check-authority.md).

`adopt` runs in the main session after the owner's `/adopt NAME`, whose
arguments as typed the session passes with `--args`: it merges
the selected main into `investigate/NAME`, admits the
investigation's Spec there with `todo_v3.py admit`, so the admission is
committed on that branch, closes the agent's tab and starts the controller
pass that opens the row's lane from that branch (docs/specs/branch-lanes.md
items 3 and 4); no records PR lands. Every investigation starts from an idea
row (`--idea-row ID`), and adopt admits the Spec into that row.

`tell --name NAME --text TEXT` delivers TEXT, prefixed `[main session] `, to
the investigation's agent, and `report --name NAME` prints the newest bare-check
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
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/barecheck/scripts"))
import bare as barecheck  # noqa: E402
import investigation_lock  # noqa: E402
import records  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
HERDR_OPS = ROOT / "harness/workers/scripts"
SPEC_TEMPLATE = Path(__file__).with_name("investigation-spec.md")
PROHIBITIONS = """Write and refine the Spec only by editing the prepared file {spec}.
Write no test case for the work in the Spec: no Acceptance section, and no test
runner, test file or test name the work adds or is judged by. A test the work
removes is named as a removal. A lane is judged by the repository's common check."""
# The rules for writing a Spec that no script enforces; `scripts/todo_v3.py`
# enforces the required `## Scope` and the form of `## Next step of`.
SPEC_RULES = """Scope states the finished behaviour and names the relevant files, not
steps; their order is the implementing agent's plan unless the order is itself
a contract of the finished work.
The Spec has no Phase, Forbidden changes, Verification, Authority or ownership
section.
Give a new draft a descriptive H1 title for ordinary adoption.
The template supplies `## Constraints`. Edit the sections for this work and
leave the fixed Constraints text to the template.
When the work must be done by an existing row's lane as its next step, the Spec
has `## Next step of` naming that row.
`## Follow-ups` holds work the owner decides to do after this Spec lands and
work that can only happen then, such as running the built thing on a real
outside service. Use one top-level `- ` item per piece of work and state what
it is asked to do in your own sentence. Omit the heading when there is no
such work. The lane's worker and checks treat these items as later work.
Adoption makes each item an `after` row. It becomes an `idea` row once this
Spec's row is done and reaches a lane through its own investigation.
`## Non-goals` holds exclusions only: what the work does not do.
When a decision changes, Scope states the new behaviour.
A Spec that replaces existing code, text or behaviour states in its Scope that
the old version is removed, naming it, and names every `.md` file outside
`docs/decisions/`, `docs/specs/` and `_dev/` that describes the old version,
to be rewritten or removed in the same work. A Spec under `docs/specs/` is
never named for rewriting: admitted Specs stay as they were adopted.
Each `## Scope` item is deliverable by the worker in the lane's worktree
without anyone acting while the lane runs, under the lane contract and the
worker instructions in `scripts/todo_v3.py` and
`harness/workers/scripts/_common.py`. Scope respects Constraints and excludes
outcomes assigned to Non-goals or Follow-ups.
`## Preconditions` is optional and identifies the completed outside work
Scope relies on. It records completed human actions and other prerequisites
outside the lane, such as a choice the owner has made, a permission or input
already available, or another row's work that has already landed on main.
A decision record the lane relies on belongs in Preconditions once it is
available for the lane to use.
Other work outside the worker's reach that the Spec mentions belongs in
`## Non-goals`.
A premise of the work that you can confirm during the investigation, by reading
or running something without changing anything, is confirmed then, before the
Spec rests on it, and is not left for the lane to find out: among them what an
outside service allows, what another repository or the main branch holds, and
whether an input the work reads exists where the lane will run.
What the fixed Constraints take a repository to hold from
`scripts/setup_repo.py` is not such a premise: they take it as given, and
a difference from it that an investigation or a bare check sees is not
raised."""
ROLE = """You are the investigate agent of investigation {name}. You talk with the
owner, who talks to you in this tab, and write and keep refining {spec} in
this conversation. The Spec states the finished behaviour and records in
`## Follow-ups` the later work the owner decides to do after this work lands.
Keep the conversation that led to it in this tab. Ask the owner every question
only the owner can answer. Ask about material design premises only the owner
can supply before writing the choices that depend on them as settled in the
Spec. When the owner settles a question by leaving the matter out of the work,
record the exclusion in `## Non-goals`. When replacing behaviour, inspect the
repository for Markdown files that describe that behaviour and name them in
Scope as the Spec writing rules require.

{checks}

A message that begins with `[bare check] ` lists findings on the Spec.
They are your starting point: check each finding yourself, using the
repository, the web and the other tools this session holds, before
acting on it, and write into the Spec nothing you have not confirmed.
Act on each finding the owner's words, a source you read or existing
behaviour settles; ask the owner about each one your own check cannot
settle, including one nothing you reach backs up, saying what you
checked and what you found.
One that begins with `[main session] ` is the main
session's. Every other message is the owner's. Talk to the owner only about the
topic, never about these commands or messages.

You record a decision unit, relation or failure only by running
`python3 {new_decision} unit|relation|failure` in this repository's main
checkout, {main_checkout}, while its HEAD is on the main branch or detached, or
from this worktree with `--root` naming that checkout's decisions root (the
directory under it that holds `units/`), and never with a decisions root in
this worktree: the command refuses there, because a record written in an
investigation's worktree has no route to main. When that checkout's HEAD is on
another branch at filing time, file nothing, never switch that checkout, and
tell the owner the premise. A premise about agent-harness itself, seen in an
investigation of another repository, you file the same way from
agent-harness's main checkout, {harness_main_checkout}, which is where
`{new_decision}` lives. A filing that reports `landed: false` on stderr you
land with `python3 {land_records} --root <a worktree of its records/ branch>`,
adding that worktree in a temporary directory with `git worktree add` on the
branch `git branch --list 'records/*'` shows for it and removing it with
`git worktree remove` (the branch kept) once `land_records.py` has printed its
result; when that landing too reports `landed: false`, tell the owner the
branch and the PR. The adoption unit `todo_v3.py admit` writes and commits in
this worktree is the tool's own record, not one you file."""
OWNER_CHECKS = """You do not aim to
finish; the owner decides when the investigation ends.
A bare check of the Spec starts only when the owner types `/barecheck {name}`,
in this tab or the main session; run it then, and never otherwise."""
# The yolo agent's own bare checks, in place of the owner's
# (docs/specs/yolomode.md items 2 to 4).
YOLO_CHECKS = """This is a yolo
investigation: write {spec} from the main session's understanding, the
repository and the records the failure left, and state the understanding's
`## Goal` as the Spec's completion condition. Run
`python3 {script} idle --name {name}` yourself, from this worktree, when you
judge the Spec ready and again after you have fixed findings; it needs no
`/barecheck {name}` from the owner. Stop when a bare check of the current Spec
finds nothing; the owner then types `/adopt {name}`."""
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
CLAUDE_MODEL = "opus"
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


def agent_argv():
    """The investigate agent's Claude argv: every tool and permission open
    (owner, 2026-11-10); spec_guard and leak-check still refuse what they
    refuse."""
    return ["--model", CLAUDE_MODEL, "--permission-mode", "bypassPermissions"]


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


def goal(understanding):
    """The text of the understanding's `## Goal` section, stripped."""
    section = re.search(r"(?ms)^## Goal[ \t]*\n(.*?)(?=^#{1,2} |\Z)", understanding)
    return section[1].strip() if section else ""


def brief_text(root, name, spec, understanding, failures=(), yolo=False, linked=()):
    prohibitions = PROHIBITIONS.replace("{spec}", spec)
    checks = YOLO_CHECKS.replace("{script}", str(Path(__file__).resolve())) if yolo else OWNER_CHECKS
    here = Path(__file__).resolve().parent
    role = (ROLE.replace("{checks}", checks).replace("{name}", name).replace("{spec}", spec)
            .replace("{main_checkout}", str(records.main_checkout(root)))
            .replace("{harness_main_checkout}", str(records.main_checkout(ROOT)))
            .replace("{new_decision}", str(here / "new_decision.py"))
            .replace("{land_records}", str(here / "land_records.py")))
    started = ("\n\n# The failure records this work started from\n" + failures_text(failures).rstrip("\n")
               if failures else "")
    inputs = "".join(f"\n- {path}" for path in linked) or "\n- (nothing was linked)"
    return ("# The main session's understanding\n\n" + understanding.rstrip("\n") + started
            + "\n\n# Your role\n\n" + role + "\n\n# Linked inputs\n\n" + LINK_RULES + "\n" + inputs
            + "\n\n# Writing the Spec\n\n" + SPEC_RULES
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
    from _worktree import WorktreeError, link_untracked, workflow_runtime
    runtime = "codex" if workflow_runtime(root) == "codex" else "claude"
    launch = ["--kind", "codex"] if runtime == "codex" else ["--", *agent_argv()]
    # NAME is the first word of the owner's /investigate arguments as the
    # session passes them, and `yolo` after it makes the investigation yolo
    # (docs/specs/yolomode.md item 1, docs/specs/discard-words.md item 4).
    words = args.args.split()
    name = herdr_name(component(words[0] if words else ""))
    yolo = words[1:2] == ["yolo"]
    directory = run_path(root, name)
    if directory.exists() or directory.is_symlink():
        raise Refused("investigation NAME already exists")
    # FILE is outside _dev/explore/NAME/, which does not exist yet.
    understanding = args.understanding.read_text(encoding="utf-8")
    if yolo and not goal(understanding):
        raise Refused("the understanding of a yolo investigation needs a nonempty `## Goal` section:"
                      " the work's completion condition as an observable result")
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
        path.write_bytes(SPEC_TEMPLATE.read_bytes())
    # deliver.py writes the start brief beside the report, in a private directory.
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    status = {"state": "running", "spec": spec, "started_at": now(), "idea_row": args.idea_row,
              "branch": branch, "worktree": str(worktree), "runtime": runtime,
              **({"yolo": True} if yolo else {})}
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
        brief.write_text(brief_text(root, name, spec, understanding, failures, yolo, links["linked"]),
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


def bare_check(directory, spec, content, *, runtime="claude"):
    """Review this Spec with the writing rules given to the investigate agent."""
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
                work = Path(temporary) / runtime
                work.mkdir()
                # Claude Code keeps a project directory and a temporary tree
                # named after this working directory after it is gone; this
                # record ties them to the investigation, and so to its row
                # (docs/specs/work-placement.md item 2).
                if runtime == "claude":
                    with open(directory / BARE_CLONES, "a", encoding="utf-8") as clones:
                        clones.write(str(work.resolve()) + "\n")
                findings = barecheck.check_investigation(work, prompt, BARE_TIMEOUT, runtime=runtime)
                write_json(directory / f"bare-{attempt}.json", {"findings": findings})
                if any(work.iterdir()):
                    raise Refused("the bare check must modify no file")
                write_json(directory / "bare-findings.json", findings)
                return {"state": "completed", "findings": len(findings), "attempts": attempt}, findings
        except InvestigationEnding:
            raise
        except Exception as exc:
            failed.append(f"attempt {attempt}: {exc}")
    return {"state": "failed", "failed": failed, "attempts": BARE_ATTEMPTS}, []


def idle(args, root):
    """The owner's /barecheck NAME, or a yolo investigation's agent: start the
    bare check of the current Spec in the background."""
    directory = run_path(root, args.name)
    with accepting_bare(directory):
        status = read_json(directory / "status.json")
        checked = status.get("bare") or {}
        content = review_spec(worktree_of(status), args.name)
        if (checked.get("state") == "completed"
                and checked.get("spec_sha256") == hashlib.sha256(content).hexdigest()):
            # The bare check already read this Spec; another run would only redraw its findings.
            return {"state": "unchanged"}
        if bare_running(status):
            # One check at a time: a second would deliver its findings out of
            # order with the first's, on different versions of the Spec.
            return {"state": "running"}
        command = [sys.executable, str(Path(__file__).resolve()), "bare", "--name", args.name]
        with open(directory / "bare.log", "ab") as log:
            process = subprocess.Popen(command,
                                       cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
        status.update(state="checking", idle_at=now(), bare_pid=process.pid, bare_group=process.pid)
        write_json(directory / "status.json", status)
    return {"state": "checking"}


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
    agent's tab."""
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
        body = "the bare check failed: " + json.dumps(record["failed"], ensure_ascii=False)
    else:
        body = summary + "."
        if findings:
            body += (f" Line numbers for {status['spec']} refer to the rendered Spec reviewed by the check."
                     " Use the quoted passages to locate the corresponding text in your draft.\n"
                     + json.dumps(findings, ensure_ascii=False, indent=1))
    if hashlib.sha256(review_spec(worktree_of(status), name)).hexdigest() != record.get("spec_sha256"):
        # The Spec (in the investigation's worktree, item 2 of
        # docs/specs/branch-lanes.md) was edited while the check ran; say so rather than let a
        # file time stand for which version was read.
        body += f"\nThis check read an earlier version of {status['spec']}; it has changed since, "
        if status.get("yolo"):
            body += (f"so `/adopt {name}` refuses until a check of the current Spec completes;"
                     f" run `python3 {Path(__file__).resolve()} idle --name {name}` again yourself.")
        else:
            body += f"so `/adopt {name}` refuses until the owner's next `/barecheck {name}` completes."
    message = directory / "bare-message.md"
    message.write_text("[bare check] " + body + "\n", encoding="utf-8")
    env = {**os.environ, "HERDR_ENV": "1"}
    bind_session(herdr["ledger"], herdr["attempt_id"])
    result = subprocess.run([sys.executable, str(HERDR_OPS / "deliver.py"), "--target", name,
                             "--created-file", herdr["ledger"], "--text-file", str(message)],
                            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    if result.returncode:
        raise Refused(f"deliver.py exited {result.returncode}: {result.stdout[-500:]}{result.stderr[-500:]}")


def bare(args, root):
    """The bare check of the current Spec, started by `idle`; the latest run's
    result is what /adopt reads."""
    directory = run_path(root, args.name)
    with accepting_bare(directory):
        status = read_json(directory / "status.json")
        pid = os.getpid()
        if status.get("bare_pid") != pid:
            if bare_running(status):
                raise Refused(f"bare check of {args.name} is already running")
            if os.getpgrp() == pid:
                # A detached child can start even if idle was interrupted
                # before recording the new process group.
                status["bare_group"] = pid
            else:
                status.pop("bare_group", None)
            status.update(state="checking", bare_pid=pid)
            write_json(directory / "status.json", status)
    content = review_spec(worktree_of(status), args.name)
    record, findings = bare_check(directory, status["spec"], content,
                                  runtime=status.get("runtime", "claude"))
    record["spec_sha256"] = hashlib.sha256(content).hexdigest()
    if record["state"] == "completed":
        # Keep an archive of delivered findings outside the review input.
        history_path = directory / "bare-history.json"
        history = read_json(history_path) if history_path.exists() else []
        write_json(history_path, [*history, {"run": len(history) + 1, "findings": findings}])
    status = read_json(directory / "status.json")
    status["bare"] = record
    status["state"] = "completed" if record["state"] == "completed" else "idle"
    write_json(directory / "status.json", status)
    if "herdr" in status:
        notify(directory, root, args.name, status, findings)
    return {"bare": status["bare"], "findings": findings}


def tell(args, root):
    """Deliver the main session's TEXT to the investigation's agent, prefixed
    `[main session] ` as the agent's role names it."""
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


def unfinished_dependencies(tree, idea_row):
    """The idea row's dependencies not done in `tree`'s state records."""
    rows = {row["id"]: row for row in records.current_rows(tree)}
    return [d for d in rows[idea_row]["depends_on"] if rows[d]["status"] != "done"]


def farm_controller():
    farm = str(ROOT / "harness/farm")
    if farm not in sys.path:
        sys.path.insert(0, farm)
    import controller
    return controller


def start_lane_pass(root, row, worktree):
    """A registered controller pass, started as controller.py `detach` starts
    one, whose request names the admitted row and the worktree its lane opens
    from (docs/specs/branch-lanes.md item 4)."""
    controller = farm_controller()
    controller.detach(controller.main_root(root), "run", "--adopted-row", row,
                      "--adopted-worktree", str(worktree))


def adopt(args, root):
    """Admit the investigation the owner's /adopt arguments name on its own
    branch, close its agent's tab, then start the pass that opens the row's
    lane from that branch."""
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("adopt must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    from todo_v3 import require_reviewed_spec

    words = args.args.split()
    name = component(words[0] if words else "")
    # Asked before anything is done, so no admitted row is left that no pass
    # opens (docs/specs/farm-any-repo.md item 4).
    controller = farm_controller()
    refusal = controller.start_refusal(controller.main_root(root))
    if refusal:
        raise Refused(f"no controller pass would start: {refusal}; /adopt {name} again once that is fixed")
    status = read_json(run_path(root, name) / "status.json")
    spec, worktree = status["spec"], worktree_of(status)
    # Only the Spec the bare check read is adopted; an edit after it waits for
    # the next bare check, which `idle` starts.
    require_reviewed_spec(review_spec(worktree, name), status.get("bare") or {}, spec, name)
    # The branch takes main's current rows and their states before the
    # admission is committed on it (docs/specs/branch-lanes.md item 3).
    main = selected_main(root)
    git(worktree, "merge", "--quiet", "--no-edit", main)
    unfinished = unfinished_dependencies(worktree, status["idea_row"])
    if unfinished:
        raise Refused(f"{status['idea_row']} depends on rows not done on main: {', '.join(unfinished)};"
                      f" /adopt {name} again once they are done")
    result = subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), "admit", "--root", str(worktree),
                             "--investigation", name, "--adopt-args", args.args, "--no-trigger",
                             "--row", status["idea_row"]],
                            cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode:
        # Whole, not a tail: a refused leak scan's hits head the scanner's
        # report, which admit leaves on its output (docs/specs/email-version.md).
        raise Refused(f"todo_v3.py admit exited {result.returncode}: "
                      f"{(result.stdout + result.stderr).strip()}")
    row = json.loads(result.stdout.strip().splitlines()[-1])
    ledger = status.get("herdr", {}).get("ledger")
    closed = herdr_call("cleanup.py", ["--created-file", ledger], root)["closed"] if ledger else []
    # The tab is closed first; only then does the lane's pass start.
    start_lane_pass(root, row["id"], worktree)
    return {"name": name, "row": row["id"], "closed": closed}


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
    for mode in ("idle", "bare"):
        p = subs.add_parser(mode, add_help=False)
        p.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    try:
        # The investigation's records live in the main checkout, which `idle`
        # and `bare` find from the investigation's worktree too
        # (docs/specs/branch-lanes.md item 2).
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        if args.mode == "start":
            result, failed = start(args, root), False
        elif args.mode == "adopt":
            result, failed = adopt(args, root), False
        elif args.mode == "idle":
            result, failed = idle(args, root), False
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
