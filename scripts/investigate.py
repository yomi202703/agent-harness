#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import investigation_lock
import records
import work_marks
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness/workers/scripts"))
import providers
from one_line_parser import OneLineParser


ROOT = Path(__file__).resolve().parents[1]
HERDR_OPS = ROOT / "harness/workers/scripts"
SPEC_TEMPLATE = Path(__file__).with_name("investigation-spec.md")
LANE_CONSTRAINTS = Path(__file__).with_name("investigation-lane-constraints.md")
ROLE = """You are the agent of investigation {name} that discusses the Spec with the owner and refines it in {spec}.

Before you raise something with the owner, find out what bears on it, locally and on the web, and bring it into the discussion.

What can be done now you do now, as the main session would, an act that cannot be undone on the owner's word; a change to a repository's code still goes through a lane. A fix better made by the narrow path, apart from a lane, is split off on the owner's `/inv split NEW` into an investigation whose Spec carries it as narrow-path items, a fix that an adopted Spec's lane or steps need included; other work that is its own matter you record, with your understanding of it, as a candidate row with `python3 {todo} candidate --summary TEXT` run in your working directory, the main checkout, for the owner to take up with `/main sort` and start with `/main inv`. What waits on an event or cannot be done from this investigation you put to the main session, which judges it, with `{board} up --text TEXT`, TEXT naming where its grounds are and each objection not resolved.

You reach the other agents on the board, with `{board}`: the agents of the investigations linked with yours and the workers of your lane. A notice in your pane names the threads with texts unread, and `{board} read --unread` shows them; `{board} post --text TEXT [--to NAME ...] [--thread WORK]` writes to the other participants of your thread, or of WORK's, which links the two investigations when WORK is another investigation. What agents agree on the board widens nothing: a Spec, a row, a decision or a lane contract changes only as it does today, and what would change one goes up with `{board} up`. The owner's words never wait on the board.

The owner's `/inv discussed` in this tab starts a bare check of your Spec by a fresh agent that has not seen your discussion; its findings come to you as a message that begins with `[review] `, and you show them to the owner and change the Spec only on the owner's word. It holds nothing back: the owner's `/inv adopt` starts the adoption. {start_rule}, and you run `{do} tool WORDS` only for the owner's line that begins with `/inv` or `$inv`, WORDS being the words typed after `inv`, never on your own judgment; this holds also when the text of the skill `inv` is no longer in your context."""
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


NEWER_CONSTRAINT = "- The Spec writes no illustrative example"


def spec_constraints(older=False):
    template = SPEC_TEMPLATE.read_text(encoding="utf-8")
    start = template.index("## Constraints\n")
    constraints = template[start:template.index("\n## ", start)].rstrip("\n") + "\n"
    if older and NEWER_CONSTRAINT in constraints:
        constraints = constraints[:constraints.index(NEWER_CONSTRAINT)]
    return constraints + LANE_CONSTRAINTS.read_text(encoding="utf-8").rstrip("\n") + "\n"


def render_spec(text, root, path, older=False):
    from todo_v3 import header_positions, relativize_own_home
    from todo_v3 import git as git_bytes

    if "\r\n" in text:
        blob = git_bytes(root, "hash-object", "-w", f"--path={path}", "--stdin",
                         input=text.encode("utf-8")).stdout.decode().strip()
        text = git_bytes(root, "cat-file", "blob", blob).stdout.decode("utf-8")

    text = relativize_own_home(text, root)
    constraints = spec_constraints(older)
    headers = header_positions(text)
    for index, (name, start, _) in enumerate(headers):
        if name == "Constraints":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:start] + constraints + ("\n" + text[end:] if end < len(text) else "")
    return text


def draft_lines(breaks, text, rendered):
    from todo_v3 import heading_lines

    def after_constraints(spec):
        sections = [(number, line) for number, line in heading_lines(spec) if line.startswith("## ")]
        index = next((n + 1 for n, (_, line) in enumerate(sections) if line == "## Constraints"), len(sections))
        return sections[index][0] if index < len(sections) else None

    old, new = after_constraints(text), after_constraints(rendered)
    if old is None or new is None or old == new:
        return list(breaks)

    def line(found):
        number = int(found.group(1))
        return f"line {number - (new - old) if number >= new else number}"

    return ["`".join(re.sub(r"\bline (\d+)\b", line, part) if index % 2 == 0 else part
                     for index, part in enumerate(each.split("`"))) for each in breaks]


def now():
    return datetime.now(timezone.utc).isoformat()


def herdr_name(name):
    sys.path.insert(0, str(HERDR_OPS))
    try:
        from spawn import NAME_RE
    finally:
        sys.path.remove(str(HERDR_OPS))
    if not NAME_RE.match(name):
        raise Refused(f"NAME {name!r} must match harness/workers spawn.py's {NAME_RE.pattern}")
    return name


def agent_launch(choice):
    return ["--kind", choice["provider"], "--model", choice["model"], "--effort", choice["effort"],
            "--profile", "investigate"]


def failures_text(failures):
    return "".join(f"\n- {f['id']}\n  premise: {f['premise']}\n  broke: {f['broke']}\n" for f in failures)


def row_failures(root, row):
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


START_RULE = "You run no command to start a check or an adoption yourself"
START_RULE_NARROW = ("Except as `# The narrow path` above says, you run no command to start a check or an adoption "
                     "yourself")


def narrow_auto_text(name):
    do = f"{ROOT / 'scripts/inv'} {name}"
    return (
        "\n\nThe owner's `/main narrow` is the owner's word for this fix: you write it and take it to main, and "
        "the owner types no further line unless you stop and ask.\n\n"
        "- Write the Spec and the scripts of its items at once from the understanding above, without first "
        "discussing them with the owner. Scope is made whole by the items, so that the lane holds only the "
        "Verification.\n"
        "- What stands in for the owner's words, and nothing else does: "
        f"`{do} narrow-discussed` is `/inv discussed`; the findings come to you as a message that begins "
        "`[review] `, and you settle each yourself: you either change the Spec or leave it as it is, and a finding "
        f"you leave you write with `{do} narrow-left --finding TEXT --why TEXT`. The check runs at most five times "
        "before the adoption, and no further once a check finds nothing. "
        f"`{do} narrow-adopt` is `/inv adopt`, which you run once a check finds nothing or the five checks are "
        "spent.\n"
        "- When a finding or a question bears on the owner's words or on what the owner meant, ask the owner in "
        "your tab, wait for the answer, and go on with it as above.\n"
        f"- When Scope needs work its items do not make, or the fix cannot be made by a script, run `{do} "
        "narrow-stop`, tell the owner why, and discuss the Spec with the owner: from then on the owner's "
        "`/inv discussed` and `/inv adopt` and the owner's word on each finding stand, as the role below says.\n"
        "- When you run `narrow-adopt`, tell the owner in your tab the findings you left and why, as its output "
        "holds them; the adoption does not wait for the owner.")


def narrow_section(name, parent=None):
    import investigation_tools
    how = ("split off" if parent is not None else "started by the owner's `/main narrow`")
    return (f"This investigation was {how} to make a fix by the narrow path. Its Spec holds that fix as items "
            "of `## Narrow path`, with Scope written with them done; its lane makes the rest of Scope and runs "
            "Verification after the items land. `## Narrow path` lies "
            + investigation_tools.narrow_form(name))


def brief_text(name, spec, understanding, failures=(), parent=None, narrow=False, fullauto_role=None):
    import investigation_states
    role = (ROLE.replace("{start_rule}", START_RULE_NARROW if narrow else START_RULE)
            .replace("{do}", investigation_states.do(name)).replace("{name}", name).replace("{spec}", spec)
            .replace("{board}", str(ROOT / "scripts/board")).replace("{todo}", str(ROOT / "scripts/todo_v3.py")))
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
                   + investigation_links.link_text(name, parent)
                   + ("\n\n# The score loop\n\n" + fullauto_role if fullauto_role
                      else "\n\n# The narrow path\n\n" + narrow_section(name, parent)))
    if narrow:
        started += "\n\n# The narrow path\n\n" + narrow_section(name) + narrow_auto_text(name)
    return opening + started + "\n\n# Your role\n\n" + role + "\n"


def git(cwd, *args):
    result = subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True)
    if result.returncode:
        raise Refused(f"git {' '.join(args)} exited {result.returncode}: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def selected_main(root):
    import repo_policy
    try:
        config = repo_policy.settings(root, required=True)
        return repo_policy.selected_main(root, config)
    except repo_policy.PolicyError as exc:
        raise Refused(str(exc)) from exc


def worktree_of(status):
    path = status.get("worktree")
    if not isinstance(path, str) or not path:
        raise Refused("status.json records no investigation worktree")
    return Path(os.path.expanduser(path))


def herdr_call(script, argv, cwd):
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
    if str(HERDR_OPS) not in sys.path:
        sys.path.append(str(HERDR_OPS))
    import _common
    import _reports
    import _worker_failure
    return _common, _reports, _worker_failure


def bind_session(ledger_path, attempt_id, rebind=True):
    C, P, F = herdr_modules()
    entries = [e for e in (C.load_ledger(ledger_path) or {}).get("created", [])
               if e.get("attempt_id") == attempt_id]
    if len(entries) != 1:
        return
    entry = entries[0]
    try:
        if not P.entry_session(entry):
            if not entry.get("pane_id"):
                return
            call = C.run_herdr(["agent", "get", entry["pane_id"]], 30)
            if call.get("exit") == 0:
                P.remember_session(ledger_path, entry, (call.get("json", {}).get("result") or {}).get("agent"))
            if not P.entry_session(entry):
                return
        if not rebind or P.entry_session(entry).get("agent") == "codex":
            return
        inventory = C.run_herdr(["agent", "list"], 30)
    except C.HerdrCallError:
        return
    agents = (inventory.get("json", {}).get("result") or {}).get("agents")
    if inventory.get("exit") != 0 or not isinstance(agents, list):
        return
    session = P.entry_session(entry)
    holders = [agent for agent in agents if isinstance(agent, dict) and P.session_identity(agent) == session
               and agent.get("pane_id") and agent.get("tab_id")
               and agent.get("agent_status") not in F.DEAD_STATUSES]
    if any(agent["pane_id"] == entry.get("pane_id") and agent["tab_id"] == entry.get("tab_id")
           for agent in holders) or len(holders) != 1:
        return
    agent = holders[0]
    if session.get("agent") == "claude" and not P.pane_names(session, agent["pane_id"]):
        return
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
    spec = f"docs/specs/{name}.md"
    advice = "give a change to landed work a Spec of its own under a new name"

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
            return (f"{spec} is held by open lane {lane['lane']}, so {advice}, and the Spec of this lane is "
                    "corrected through its kept agent (`investigate.py amend`)")
        if not holds(main):
            return f"{spec} is held by open lane {lane['lane']}, so {advice}"
    return f"{spec} is held by the selected main, so {advice}" if holds(main) else None


def starting_session():
    try:
        sys.path.insert(0, str(ROOT))
        from harness.supervisor.supervisor import caller_identity
        found = caller_identity()
        return {"session": found["session"], "runtime": found["runtime"]}
    except (OSError, ValueError, KeyError):
        return {}


def given_once(values, flag):
    if values is None:
        return None
    if len(values) > 1:
        raise Refused(f"{flag} is given {len(values)} times, and a start takes it once")
    if not values[0].strip() or values[0].startswith("--"):
        raise Refused(f"{flag} is given with no value")
    return values[0]


def starting_checks(root, model=None, effort=None, parent=None):
    import repo_policy
    config = root / repo_policy.CONFIG
    if not config.exists() and not config.is_symlink():
        raise Refused(f"{root} requires {repo_policy.CONFIG}, so run scripts/setup_repo.py "
                      "with --root and --hosting before starting an investigation")
    if os.environ.get("HERDR_ENV") != "1":
        raise Refused("start must run inside a herdr pane (HERDR_ENV=1), as the harness/workers scripts do")
    herdr_modules()
    try:
        if parent is None:
            choice = providers.start_choice(model, effort, ROOT)
        else:
            try:
                held = read_json(run_path(root, parent) / "status.json")
            except FileNotFoundError:
                raise Refused(f"investigation {parent!r} does not exist or has ended")
            choice = providers.inherited_choice(held, parent, providers.supervisor_lists())
    except providers.ChoiceRefused as exc:
        raise Refused(str(exc))
    import todo_v3
    try:
        todo_v3.complete_note(root)
    except todo_v3.V3Error as exc:
        raise Refused(str(exc)) from exc
    return choice


def new_name(root, word):
    name = herdr_name(component(word))
    directory = run_path(root, name)
    if directory.exists() or directory.is_symlink():
        raise Refused("investigation NAME already exists")
    return name


def idea_of(root, identity):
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
    return idea, states[identity][-1][0]


def free_name(root, name):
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
    choice = starting_checks(root, given_once(getattr(args, "model", None), "--model"),
                             given_once(getattr(args, "effort", None), "--effort"))
    words = args.args.split()
    name = new_name(root, words[0] if words else "")
    understanding = args.understanding.read_text(encoding="utf-8")
    idea, row_state = idea_of(root, args.idea_row)
    failures = row_failures(root, idea)
    investigation_links.read(root)
    free_name(root, name)
    return launch(root, name, args.idea_row, understanding, failures, choice, starting_session(),
                  row_state=row_state, narrow=args.narrow)


def spec_draft(root, name):
    from todo_v3 import relativize_own_home
    main = records.main_checkout(Path(root))
    text = SPEC_TEMPLATE.read_text(encoding="utf-8")
    return text.replace("{name}", name).replace("{repository}", relativize_own_home(str(main), main))


def launch(root, name, idea_row, understanding, failures, choice, session, parent=None, words=None, row_state=None,
           narrow=False, fullauto=None):
    import investigation_links
    from _worktree import WorktreeError, declared_links
    try:
        linked = [p.rstrip("/") for p in declared_links(root) if (root / p.rstrip("/")).exists()]
    except (WorktreeError, OSError):
        linked = []
    investigation_links.drop_name(root, name)
    import board_service
    board_service.ensure_investigation_thread(board_service.B.state_directory(), root, name)
    directory = run_path(root, name)
    directory.mkdir(parents=True, mode=0o700)
    (directory / "herdr").mkdir(mode=0o700)
    draft = directory / f"{name}.md"
    draft.write_text(spec_draft(root, name), encoding="utf-8")
    if fullauto:
        import fullauto_round
        draft.write_text(fullauto_round.insert_section(draft.read_text(encoding="utf-8"), fullauto["section"]),
                         encoding="utf-8")
        record = Path(records.main_checkout(root)) / "docs/fullauto" / fullauto["folder"]
        if record.is_dir():
            import shutil
            shutil.copytree(record, directory / "fullauto-record")
    ledger, report = directory / "herdr/ledger.json", directory / "report.md"
    relative = draft.relative_to(root).as_posix()
    import investigation_tools
    started_at = now()
    status = {"state": "running", "spec": f"docs/specs/{name}.md", "draft": relative, "started_at": started_at,
              work_marks.RECORDED: work_marks.investigation_value(name, started_at),
              "idea_row": idea_row, "row_state": row_state, **choice, **session, "agent_state": "discussing",
              investigation_tools.RECORD: investigation_tools.fresh(
                  narrow=(parent is not None and not fullauto) or narrow, narrow_auto=narrow,
                  fullauto={**{key: fullauto[key] for key in ("folder", "round", "auto")},
                            "section_sha256": hashlib.sha256(fullauto["section"].encode()).hexdigest()}
                  if fullauto else None)}
    if parent is not None:
        status["spin_off"] = {"from": parent, "words": words}
    write_json(directory / "status.json", status)

    def record(**changes):
        with investigation_lock.locked(directory):
            write_json(directory / "status.json", {**read_json(directory / "status.json"), **changes})

    herdr = {"ledger": str(ledger), "report": str(report)}
    try:
        origin = []
        if parent is not None:
            investigation_links.add(root, parent, name)
            origin = ["--origin", f"{session['runtime']}:{session['session']}"]
        spawned = herdr_call("spawn.py", [
            "--name", name, "--created-file", str(ledger), "--report", str(report),
            "--cwd", str(root), *origin, *agent_launch(choice)], root)
        herdr.update(tab_id=spawned.get("tab_id"), pane_id=spawned.get("pane_id"),
                     attempt_id=spawned["attempt_id"])
        record(herdr=herdr)
        brief = directory / "brief.md"
        brief.write_text(brief_text(name, relative, understanding, failures, parent, narrow,
                                    fullauto["role"] if fullauto else None), encoding="utf-8")
        herdr_call("deliver.py", ["--target", name, "--created-file", str(ledger),
                                  "--text-file", str(brief)], root)
        bind_session(str(ledger), herdr["attempt_id"], rebind=False)
        if fullauto:
            import investigation_states
            investigation_states.ask_to_send(root, name)
    except (ValueError, OSError) as exc:
        if "attempt_id" not in herdr and not ledger_has_entry(ledger) and withdraw_start(root, name, directory):
            raise
        record(state="failed", failed=str(exc), herdr=herdr)
        raise
    return {"directory": str(directory), "name": name, "spec": str(draft), **herdr, "linked": linked}


def ledger_has_entry(ledger):
    C, _, _ = herdr_modules()
    try:
        return bool((C.load_ledger(str(ledger)) or {}).get("created"))
    except (OSError, ValueError, AttributeError):
        return True


def withdraw_start(root, name, directory):
    import shutil
    import investigation_links
    try:
        shutil.rmtree(directory)
    except OSError:
        return False
    try:
        investigation_links.drop_name(root, name)
    except (OSError, ValueError):
        pass
    return True


def spin_off(args, root):
    import investigation_links
    import investigation_states
    import todo_v3
    parent = component(args.name)
    words = args.words.strip()
    if not words:
        raise Refused("spin-off needs --words TEXT, the owner's words")
    choice = starting_checks(root, parent=parent)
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
        for row in records.current_rows(root):
            if row.get("status") == "idea" and todo_v3.idea_text(row)[1] == summary:
                idea, row_state = idea_of(root, row["id"])
                failures = row_failures(root, idea)
                untaken(row["id"])
    free_name(root, name)
    import investigation_tools
    with accepting(run_path(root, parent)):
        held = read_json(run_path(root, parent) / "status.json")
        investigation_tools.gate(parent, held, "split", name)
        taken = investigation_tools.take(held, "split", name)
        if taken:
            write_json(run_path(root, parent) / "status.json", held)

    identity = args.idea_row
    try:
        if summary is not None:
            with todo_v3.record_checkout(root) as tree:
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
                row_state = records.row_states(root)[identity][0][0]
        try:
            result = launch(root, name, identity, understanding, failures, choice, who, parent, words, row_state)
        except Exception:
            if taken and not run_path(root, name).exists():
                give_back_split(root, parent, name)
            raise
    except Exception as exc:
        if summary is None or identity is None:
            raise
        if run_path(root, name).is_dir():
            raise Refused(f"idea row {identity} was recorded and {name} failed to start: {exc}") from exc
        raise Refused(f"idea row {identity} was recorded and {name} was not started, so give the same command "
                      f"with `--idea-row {identity}` in place of `--summary` once the main checkout holds the row: "
                      f"{exc}") from exc
    return {**result, "idea_row": identity, "message": investigation_links.link_text(parent, name)}


def give_back_split(root, parent, name):
    import investigation_tools
    try:
        with accepting(run_path(root, parent)):
            held = read_json(run_path(root, parent) / "status.json")
            investigation_tools.add(held, "split", name)
            write_json(run_path(root, parent) / "status.json", held)
    except (InvestigationEnding, OSError, ValueError):
        pass


@contextmanager
def accepting(directory):
    ending = directory / investigation_lock.ENDING
    refusal = f"investigation {directory.name} is ending, so a new one starts with the owner's /main inv"
    if ending.exists():
        raise InvestigationEnding(refusal)
    with investigation_lock.locked(directory):
        if ending.exists():
            raise InvestigationEnding(refusal)
        yield


def alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tool(args, root):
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


ADOPTION_STARTED = ("The adoption has started, and the Supervisor lands the Spec's narrow-path items on main, "
                    "admits the Spec, opens its lane and tells you in a message that the lane is open or why the "
                    "adoption was refused.")


def lane_agent():
    sys.path.insert(0, str(ROOT / "harness/farm"))
    import lane_agent as module
    return module


def main(argv=None):
    parser = OneLineParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    p = subs.add_parser("start", add_help=False)
    p.add_argument("--understanding", type=Path, required=True)
    p.add_argument("--args", metavar="TEXT", required=True)
    p.add_argument("--idea-row", metavar="ID", required=True)
    p.add_argument("--model", metavar="MODEL", action="append")
    p.add_argument("--effort", metavar="EFFORT", action="append")
    p.add_argument("--narrow", action="store_true")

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
    command("links")
    command("discussing")
    subs.add_parser("resume", add_help=False).add_argument("--name", action="append")
    p = command("amend")
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--words", metavar="TEXT", required=True)
    command("accept").add_argument("--words", metavar="TEXT", required=True)
    p = command("park")
    p.add_argument("--item", metavar="ID", required=True)
    p.add_argument("--until", metavar="TEXT", required=True)
    command("lane-tests").add_argument("--made", action="store_true")
    command("tool").add_argument("words", nargs=argparse.REMAINDER)
    command("merge").add_argument("--with", dest="other", metavar="OTHER", required=True)
    command("merge-step").add_argument("--with", dest="other", metavar="OTHER", required=True)
    command("bare").add_argument("--run", required=True)
    command("watch")
    command("fullauto-discussed")
    command("fullauto-adopt")
    p = command("fullauto-left")
    p.add_argument("--finding", required=True)
    p.add_argument("--why", required=True)
    command("fullauto-next")
    command("narrow-discussed")
    command("narrow-adopt")
    command("narrow-stop")
    p = command("narrow-left")
    p.add_argument("--finding", required=True)
    p.add_argument("--why", required=True)
    command("opened").add_argument("--lane", required=True)
    for name in ("item", "run-tests"):
        p = subs.add_parser(name, add_help=False)
        p.add_argument("--lane", required=True)
        p.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        root = records.main_checkout(Path.cwd().resolve()).resolve()
        failed = False
        if args.mode == "start":
            result = start(args, root)
        elif args.mode == "spin-off":
            result = spin_off(args, root)
        elif args.mode == "links":
            import investigation_links
            result = investigation_links.links(args, root)
        elif args.mode == "resume":
            import investigation_resume
            return investigation_resume.run(args, root)
        elif args.mode == "bare":
            import investigation_bare
            result = investigation_bare.run(args, root)
        elif args.mode in ("watch", "discussing"):
            import investigation_states
            result = getattr(investigation_states, args.mode)(args, root)
        elif args.mode == "tool":
            answer = tool(args, root)
            print(answer["text"])
            return int(bool(answer.get("refused")))
        elif args.mode.startswith("fullauto-"):
            import fullauto_round
            result = {"fullauto-discussed": fullauto_round.discussed, "fullauto-adopt": fullauto_round.adopt,
                      "fullauto-left": fullauto_round.left, "fullauto-next": fullauto_round.next_round}[args.mode](args, root)
            failed = bool(result.get("refused"))
        elif args.mode.startswith("narrow-"):
            import narrow_round
            result = {"narrow-discussed": narrow_round.discussed, "narrow-adopt": narrow_round.adopt,
                      "narrow-left": narrow_round.left, "narrow-stop": narrow_round.stop}[args.mode](args, root)
            failed = bool(result.get("refused"))
        elif args.mode in ("merge", "merge-step"):
            import investigation_merge
            result = (investigation_merge.merge if args.mode == "merge" else investigation_merge.merge_step)(args, root)
            failed = bool(result.get("failed"))
        else:
            result = getattr(lane_agent(), args.mode.replace("-", "_"))(args, root)
        print(json.dumps(result, ensure_ascii=False))
        return int(failed)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ERROR investigation refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
