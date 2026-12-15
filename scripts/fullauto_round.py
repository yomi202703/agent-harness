from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import fullauto as F
import investigate as I
import investigation_states as states
import investigation_tools as tools
import records

IDLE_NUDGE_SPEC = "docs/specs/idle-nudge.md"
LATER_NAME = re.compile(r"[a-z][a-z0-9_-]*")


def idle_nudge_landed(root: Path) -> bool:
    return any(row.get("spec") == IDLE_NUDGE_SPEC and row.get("status") == "done"
               for row in records.current_rows(root))


IDLE_NUDGE_BREAK = (f"no fullauto round runs before idle-nudge has landed ({IDLE_NUDGE_SPEC} has no done row), "
                    "and until then load-line S1's limits stand")


def held(root: Path, name: str, *, auto: bool = False) -> tuple[Path, dict, dict]:
    name = I.component(name)
    directory = I.run_path(root, name)
    if not (directory / "status.json").exists():
        raise I.Refused(f"no investigation {name!r} is open here")
    status = I.read_json(directory / "status.json")
    record = tools.fullauto(status)
    if record is None:
        raise I.Refused(f"investigation {name} is no fullauto investigation: the owner's `/inv fullauto` was not "
                        "typed in its tab and it was not started by a fullauto round")
    if auto and not record.get("auto"):
        raise I.Refused(f"investigation {name} is the first round of its fullauto, which the owner's own words "
                        "start: the owner types `/inv discussed` and `/inv adopt` in its tab")
    return directory, status, record


CHECK_STARTED = ("A bare check of the Spec as it stands has started, by a fresh agent that has not seen this round. What "
                 "it finds comes to you as a message that begins with `[review] `, and you answer it yourself. Do not "
                 "wait for it. A change to the Spec while it runs stops it.")


def discussed(args, root: Path) -> dict:
    import investigation_bare
    name = I.component(args.name)
    directory, _, _ = held(root, name, auto=True)
    with I.accepting(directory):
        status = I.read_json(directory / "status.json")
        if states.current(root, name, status) != "discussing":
            raise I.Refused(f"investigation {name} is not in discussing")
        investigation_bare.start(root, name, directory, status)
    return {"text": CHECK_STARTED, "runs": I.read_json(directory / "status.json").get("bare_runs")}


def adopt(args, root: Path) -> dict:
    name = I.component(args.name)
    held(root, name, auto=True)
    result = states.adopt(root, name)
    if result.get("held"):
        return {"text": states.held_text(name, result["held"]), "refused": True}
    return {"text": tools.tool_text(name, "adopt", None) + " " + I.ADOPTION_STARTED, "refused": False}


def left(args, root: Path) -> dict:
    name = I.component(args.name)
    directory, _, _ = held(root, name)
    place = directory / "fullauto"
    place.mkdir(exist_ok=True)
    path = place / "left-findings.md"
    with path.open("a", encoding="utf-8") as stream:
        stream.write(f"- finding: {' '.join(args.finding.split())}\n  why left: {' '.join(args.why.split())}\n")
    return {"written": str(path)}



def main_text(root: Path, path: str) -> str:
    commit = I.selected_main(root)
    done = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if done.returncode:
        raise I.Refused(f"{path} is not on the selected main: {done.stderr.strip()[-200:]}")
    return done.stdout


def lane_landed(root: Path, status: dict) -> bool:
    lanes = states.row_lanes(root, status.get("idea_row"), status.get("started_at"))
    return bool(lanes) and all(lane.get("closed_at") for lane in lanes)


def run_on_main(root: Path, fields: dict) -> tuple[float | None, str]:
    import _worktree
    commit = I.selected_main(root)
    base = Path(tempfile.mkdtemp(prefix="fullauto-main-", dir=root.parent))
    tree = base / "tree"
    try:
        I.git(root, "worktree", "add", "--quiet", "--detach", str(tree), commit)
        _worktree.link_untracked(records.main_checkout(root), tree)
        return F.reward_value(tree, fields)
    finally:
        subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", "--force", str(tree)],
                       capture_output=True, stdin=subprocess.DEVNULL)
        shutil.rmtree(base, ignore_errors=True)
        subprocess.run(["git", "-C", str(root), "worktree", "prune"], capture_output=True,
                       stdin=subprocess.DEVNULL)


def next_name(folder: str, number: int) -> str:
    stem = re.sub(r"[^a-z0-9_-]", "-", folder.lower())[:24].strip("-") or "fullauto"
    return f"{stem}-r{number}"


def insert_section(draft: str, section: str) -> str:
    marker = "## Constraints\n"
    return draft.replace(marker, section.rstrip("\n") + "\n\n" + marker, 1)


def section_text(spec: str) -> str:
    from todo_v3 import header_positions
    headers = header_positions(spec)
    for index, (heading, start, _) in enumerate(headers):
        if heading == F.HEADING:
            end = headers[index + 1][1] if index + 1 < len(headers) else len(spec)
            return spec[start:end].rstrip("\n") + "\n"
    raise I.Refused("the Spec holds no ## Fullauto")


def round_section(name: str, folder: str, number: int, previous: str, target: float, direction: str,
                  reward: str, copy: str) -> str:
    return (
        f"This is round {number} of a fullauto, a loop toward the best value of one measured metric that runs with "
        f"no person (docs/specs/score-loop.md). The target is {target}, {direction} being better, and the reward "
        f"command is `{reward}`. Round {number - 1} was investigation {previous}; its lane has landed and the target "
        f"is not met. The loop's record is a copy at {copy}, one text file for each experiment of the earlier "
        f"rounds (its original is docs/fullauto/{folder}/ on main).\n\n"
        "What stands in for the owner's words in this round, and nothing else does:\n"
        f"- `/inv discussed` is `{I.ROOT / 'scripts/inv'} {name} fullauto-discussed`; the findings come to you as a "
        "message that begins `[review] `, and you answer it yourself: for each finding you either change the Spec "
        "or leave it as it is. The Spec holds no word on a finding you left; write why you left it with "
        f"`{I.ROOT / 'scripts/inv'} {name} fullauto-left --finding TEXT --why TEXT`. The check runs at most five "
        "times before the adoption, and no further once a check finds nothing.\n"
        f"- `/inv adopt` is `{I.ROOT / 'scripts/inv'} {name} fullauto-adopt`.\n\n"
        "Write the Spec of this round. It states the requirement, the reward command and candidate changes, not "
        "the work itself; the lane runs the candidates against the reward and proposes none of its own, so the "
        "new directions are yours. Its `## Preconditions` cite the results of the earlier rounds from the record "
        "and hold the hold-out command's value, which you run once on main now. While the target is unmet, the "
        "Spec holds at least one candidate not closed before; a candidate the record shows closed is not tried "
        "again without a materially new reason. `## Fullauto` is already in the draft as the earlier round left "
        "it, and is not changed. The kinds of act that cannot be undone and their limits are those it records: "
        "do within them what the round needs, and nothing beyond.")


def next_round(args, root: Path) -> dict:
    import investigation_links
    import todo_v3
    previous = I.component(args.name)
    directory = I.run_path(root, previous)
    status = I.read_json(directory / "status.json")
    record = tools.fullauto(status)
    if record is None:
        return {"round": None, "why": f"investigation {previous} is no fullauto round"}
    if not idle_nudge_landed(root):
        raise I.Refused(IDLE_NUDGE_BREAK)
    if not lane_landed(root, status):
        raise I.Refused(f"the lane of investigation {previous} has not landed")
    folder, number = record["folder"], int(record.get("round", 1)) + 1
    name = next_name(folder, number)
    if I.run_path(root, name).exists():
        return {"round": number, "name": name, "started": False, "why": "its investigation exists already"}
    I.herdr_name(name)
    I.free_name(root, name)
    spec = main_text(root, f"docs/specs/{previous}.md")
    fields, breaks = F.read_section(spec)
    if fields is None or breaks or F.unfilled(fields):
        raise I.Refused(f"the Spec of {previous} holds no ## Fullauto that is filled and whole")
    target, direction = F.target_of(fields)
    value, why = run_on_main(root, fields)
    if value is None:
        raise I.Refused(f"the reward command did not run on main: {why}")
    if F.met(value, target, direction):
        what = (f"Fullauto {folder} ended after round {number - 1}: the reward command run on main prints {value}, "
                f"at or past the target {target}.")
        _tell(root, status, what)
        return {"round": number - 1, "ended": True, "value": value, "target": target}
    summary = (f"Round {number} of the score loop {folder}: bring the reward at or past {target} ({direction} is "
               f"better). The reward command run on main after round {number - 1} prints {value}. The loop's record "
               f"is docs/fullauto/{folder}/.")
    choice = I.starting_checks(root, parent=previous)
    who = states.origin(root, status)
    if not who.get("session") or who.get("runtime") not in ("claude", "codex"):
        raise I.Refused(f"investigation {previous} has no main session")
    understanding = (f"Round {number - 1} of the score loop {folder} ended with its lane landed. The reward command "
                     f"run on main prints {value}; the target is {target}.\n")
    identity = next((row["id"] for row in records.current_rows(root)
                     if row.get("status") == "idea" and todo_v3.idea_text(row)[1] == summary), None)
    if identity is None:
        with todo_v3.record_checkout(root) as tree:
            known = {row["id"] for row in records.current_rows(root, tree)}
            identity = todo_v3.idea(tree, summary)["id"]
            landing = todo_v3.land_row(root, tree)
        if not landing.get("landed") and identity not in known:
            raise I.Refused(f"the row did not land: {landing.get('reason')}")
    row_state = records.row_states(root)[identity][0][0]
    copy = str(I.run_path(root, name) / "fullauto-record")
    section = round_section(name, folder, number, previous, target, direction,
                            " ".join(F.value_of(fields, "reward")), copy)
    result = I.launch(root, name, identity, understanding, [], choice, who, previous,
                      f"fullauto round {number} of {folder}, started by the Supervisor with no person", row_state,
                      fullauto=dict(folder=folder, round=number, auto=True, section=section_text(spec),
                                    role=section))
    _tell(root, I.read_json(Path(result["directory"]) / "status.json"),
          f"Round {number} of fullauto {folder}: round {number - 1} ({previous}) landed with the target not met "
          f"(the reward on main prints {value}, the target is {target}). The idea row {identity} is recorded and "
          f"investigation {name} is started with a fresh agent. " + investigation_links.link_text(previous, name))
    return {"round": number, "name": name, "idea_row": identity, "value": value, "started": True,
            "directory": result["directory"]}


def _tell(root: Path, status: dict, text: str) -> None:
    states.notice(root, status, text)
