"""The links between the investigations of one repository
(docs/specs/spec-link.md).

An investigation is what `investigate.py start` or `spin-off` starts. The links
of a repository are one record, `_dev/explore/links.json` of its main checkout:
`{"links": [{"names": [A, B], "first": NAME or null}]}`, `first` naming the one
of the two that lands first once the owner has said so. A link of two names is
*linked* while the record holds it and *none* otherwise; only `link`, `spin-off`
and the start of a new investigation under the name of an ended one change it
(rows T1-T8 of that Spec's table). Each change is made under the record's own
lock, from reading it to replacing the file as a whole; reading takes no lock.

This module also says where a linked Spec stands, makes the texts that tell an
agent or a lane's workers of it, and tells the agents of the linked
investigations that a Spec has landed.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path

import investigate as I
import investigation_states as states
import records

RECORD = "links.json"
LOCK = "links.lock"
WAITED_FOR = ("draft", "in a lane")


class LinksError(I.Refused):
    """The record of the links, or what it names, cannot be read."""


# ---------------------------------------------------------------- the record


def record_path(root: Path) -> Path:
    return Path(root) / "_dev/explore" / RECORD


def read(root: Path) -> list[dict]:
    """Every link of the repository; none when it has no record."""
    path = record_path(root)
    try:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        found = json.loads(text)["links"]
        if not isinstance(found, list):
            raise ValueError("`links` is not a list")
        for link in found:
            names = link["names"]
            if (not isinstance(names, list) or len(names) != 2 or names[0] == names[1]
                    or link["first"] not in (None, *names)):
                raise ValueError(f"not a link of two names: {link!r}")
            for name in names:
                I.component(name)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LinksError(f"the links cannot be read: {path}: {error}") from error
    return found


@contextmanager
def changing(root: Path):
    """The links, to be changed in place under the record's lock; the file is
    replaced when they differ at the end."""
    path = record_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / LOCK).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        links = read(root)
        before = json.dumps(links)
        yield links
        if json.dumps(links) != before:
            I.write_json(path, {"links": links})


def add(root: Path, name: str, other: str, first: str | None = None) -> None:
    """Link the two. `first` is a name of theirs, `none`, which takes the order
    back, or None, which leaves it as it is."""
    with changing(root) as links:
        link = next((each for each in links if set(each["names"]) == {name, other}), None)
        if link is None:
            link = {"names": [name, other], "first": None}
            links.append(link)
        if first is not None:
            link["first"] = None if first == "none" else first


def drop_name(root: Path, name: str) -> None:
    """Take every link of NAME out: a new investigation starts under the name of
    one that has ended (T7)."""
    if not any(name in link["names"] for link in read(root)):
        return
    with changing(root) as links:
        links[:] = [link for link in links if name not in link["names"]]


def partners(root: Path, name: str) -> list[tuple[str, str | None]]:
    """(other, which lands first or None) of each link of NAME."""
    return [(next(each for each in link["names"] if each != name), link["first"])
            for link in read(root) if name in link["names"]]


# ---------------------------------------------------------- where each stands


def status_of(root: Path, name: str) -> dict | None:
    """The investigation's status.json, or None when its directory holds none."""
    path = I.run_path(root, name) / "status.json"
    try:
        status = I.read_json(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise LinksError(f"investigation {name} cannot be read: {path}: {error}") from error
    if not isinstance(status, dict):
        raise LinksError(f"investigation {name} cannot be read: {path} holds no object")
    return status


def live(root: Path, name: str) -> dict | None:
    """The status of an investigation that exists and has not ended, else None."""
    status = status_of(root, name)
    if status is None or states.over(root, name, status):
        return None
    return status


def names(root: Path) -> list[str]:
    """The name of every directory of `_dev/explore/` that holds a status.json."""
    return sorted(path.parent.name for path in (Path(root) / "_dev/explore").glob("*/status.json"))


def lane_worktree(root: Path, status: dict) -> Path:
    for lane in records.lanes(root):
        if (lane.get("row_id") == status.get("idea_row") and not lane.get("closed_at")
                and isinstance(lane.get("worktree"), str)):
            return Path(os.path.expanduser(lane["worktree"]))
    return I.worktree_of(status)


def standing(root: Path, name: str) -> tuple[str, Path | None]:
    """Where NAME's Spec stands now: (landed | in a lane | draft | given up,
    its absolute path or None)."""
    root = Path(root).resolve()
    landed = root / "docs/specs" / f"{I.component(name)}.md"
    if landed.is_file():
        return "landed", landed
    status = live(root, name)
    if status is None:
        return "given up", None
    if states.current(root, name, status) == "adopted":
        return "in a lane", lane_worktree(root, status) / "docs/specs" / f"{name}.md"
    return "draft", states.spec_file(root, name, status).resolve()


def entry(root: Path, name: str) -> dict:
    stands, path = standing(root, name)
    return {"name": name, "stands": stands, "spec": str(path) if path else None}


def report(root: Path, name: str) -> dict:
    """What `links --name NAME` prints."""
    found = partners(root, name)
    if not found and status_of(root, name) is None:
        raise I.Refused(f"no investigation {name!r} exists here")
    linked = []
    for other, first in found:
        shown = entry(root, other)
        linked.append({**shown, "lands_first": first,
                       "waited_for": first == other and shown["stands"] in WAITED_FOR})
    others = []
    for other in names(root):
        if other == name or any(other == each for each, _ in found):
            continue
        try:
            if live(root, other) is not None:
                others.append(entry(root, other))
        except (OSError, ValueError, KeyError):
            continue  # One unreadable investigation does not hide the rest.
    return {"name": name, "linked": linked, "not_linked": others}


def reading(root: Path, name: str) -> list[tuple[str, str | None, str]]:
    """(other, which of the two lands first, where the other's Spec stands) of
    each link of NAME, from one reading of where each stands. What is waited for
    and what is untold are both judged from it, so a Spec that lands meanwhile is
    either still waited for or untold."""
    return [(other, first, standing(root, other)[0]) for other, first in partners(root, name)]


def waited_in(found: list[tuple[str, str | None, str]]) -> list[str]:
    """The linked investigations of a reading that land before the reading's
    investigation and whose Spec is neither landed nor given up."""
    return [other for other, first, stands in found if first == other and stands in WAITED_FOR]


def waited_for(root: Path, name: str) -> list[str]:
    """The linked investigations that land before NAME and whose Spec is
    neither landed nor given up."""
    return waited_in(reading(root, name))


def landing_recorded(status: dict, landed: str) -> bool:
    """Whether the investigation holds a record of a message of the landing of
    LANDED's Spec, sent or not."""
    return any(each["kind"] == "landing" and each.get("spec") == f"docs/specs/{landed}.md"
               for each in status.get("messages", []))


def untold_in(found: list[tuple[str, str | None, str]], status: dict) -> list[str]:
    """The linked investigations of a reading whose Spec has landed and of whose
    landing the investigation holds no record of a message."""
    return [other for other, _, stands in found if stands == "landed" and not landing_recorded(status, other)]


def landing_merge(root: Path, landed: str) -> str:
    """The merge that brought the Spec of LANDED to the main checkout's main: the
    first-parent commit that added it, or the main's newest commit when none is
    found."""
    path = f"docs/specs/{I.component(landed)}.md"
    try:
        added = I.git(root, "log", "--first-parent", "--diff-filter=A", "--format=%H", "HEAD", "--", path).split()
        return added[-1] if added else I.git(root, "rev-parse", "HEAD")
    except I.Refused:
        return "unknown"


# ---------------------------------------------------------------- the texts


def links_command(name: str, script: Path | None = None) -> str:
    return f"python3 {script or states.SCRIPT} links --name {name}"


def link_message(name: str, other: str) -> str:
    """The message of a link, for the agent of NAME (docs/specs/agent-texts.md item 5)."""
    return (f"[link] Investigation {other} is linked with yours.\n"
            "Read its Spec before you settle something it shares with yours, and change only your own. "
            f"`{states.do(name)} links` shows the linked investigations, which of two lands first and where each "
            "Spec stands.")


def landing_message(root: Path, name: str, landed: str, merge: str) -> str:
    """The message that tells the agent of NAME that the Spec of the linked
    investigation LANDED is on main (docs/specs/agent-texts.md item 5)."""
    # `follow_remote` can run from a worktree's copy of this file, which goes
    # away; the command is that of the harness's main checkout.
    command = f"{records.main_checkout(I.ROOT) / 'scripts/inv'} {name}"
    return (f"[link] The Spec of investigation {landed}, linked with yours, has landed in merge {merge}.\n"
            "Check whether your Spec still agrees with main as it is now. Once its adoption has begun, change it "
            f"only through `{command} amend --spec FILE --words TEXT`, on the owner's words.")


def worker_text(root: Path, name: str) -> str:
    """What the task text of a round holds about the Specs linked with the
    investigation NAME of the lane, or "" when there is none."""
    try:
        found = [(entry(root, other), first) for other, first in partners(root, name)]
    except (OSError, ValueError, KeyError) as error:
        return f"\nLinked Specs: the links could not be read: {error}\n"
    if not found:
        return ""
    lines = []
    for each, first in found:
        order = f"; of the two, {first} lands first" if first else ""
        where = f", {each['spec']}" if each["spec"] else ""
        lines.append(f"- {each['name']}: {each['stands']}{where}{order}\n")
    return (f"\nLinked Specs. Your Spec, {name}, is linked with these; this is where each stood when this text was "
            "made:\n" + "".join(lines)
            + f"A Spec may have moved on since: `{links_command(name)}` prints where it stands now. The linked Specs "
              "are there to be read, above all for what your own Spec needs of another part. Implement only your own "
              "Spec. A draft can still change.\n")


# ---------------------------------------------------------------- commands


def link(args, root: Path) -> dict:
    """`link --name NAME --with OTHER [--first WHO]` (rows T1, T2, T5, T6). A
    refused run changes nothing."""
    name, other = I.component(args.name), I.component(args.other)
    if name == other:
        raise I.Refused("an investigation is not linked with itself")
    if args.first not in (None, name, other, "none"):
        raise I.Refused(f"--first takes {name}, {other} or none, not {args.first!r}")
    read(root)
    for each in (name, other):
        if live(root, each) is None:
            raise I.Refused(f"investigation {each!r} does not exist or has ended")
    directory = I.run_path(root, other)
    with I.accepting_bare(directory):
        status = live(root, other)
        if status is None:
            raise I.Refused(f"investigation {other!r} does not exist or has ended")
        # Asked for first, so a refused request leaves nothing written; the
        # watcher it starts reads the status under the lock held here.
        states.hand_over_watch(root, other)
        add(root, name, other, args.first)
        states.add_message(directory, status, "link", link_message(other, name), **{"with": name})
        I.write_json(directory / "status.json", status)
    first = next(first for each, first in partners(root, name) if each == other)
    return {"name": name, "with": other, "lands_first": first, "message": link_message(name, other)}


def links(args, root: Path) -> dict:
    return report(root, I.component(args.name))


# ---------------------------------------------------------------- a landing


def tell_landing(root: Path, name: str, landed: str, lane: str, merge: str) -> None:
    """Keep, once for the Spec, the message of LANDED's landing for the agent of
    NAME, unless that investigation has ended or holds a record of one already
    (`state` can have recorded it), and ask for its watcher."""
    directory = I.run_path(root, name)
    with I.investigation_lock.locked(directory, missing_ok=True) as held:
        if held is None or (directory / I.investigation_lock.ENDING).exists():
            return
        status = live(root, name)
        if status is None:
            return
        kept = next((each for each in status.get("messages", [])
                     if each["kind"] == "landing" and each.get("spec") == f"docs/specs/{landed}.md"), None)
        if kept is None:
            states.add_message(directory, status, "landing", landing_message(root, name, landed, merge),
                               spec=f"docs/specs/{landed}.md", lane=lane, merge=merge)
            I.write_json(directory / "status.json", status)
        elif kept["state"] == "ended":
            return
        states.hand_over_watch(root, name)


def tell_landed(root: Path, landed: str, lane: str, merge: str) -> list[str]:
    """Tell each investigation linked with LANDED that its Spec is on main;
    returns the problems, which name the Spec and those not told."""
    spec = f"docs/specs/{landed}.md"
    try:
        linked = [other for other, _ in partners(root, landed)]
    except (OSError, ValueError, KeyError) as error:
        return [f"{spec} has landed, and no linked investigation was told: {error}"]
    problems = []
    for other in linked:
        try:
            tell_landing(root, other, landed, lane, merge)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            problems.append(f"{spec} has landed, and investigation {other} was not told: {error}")
    return problems
