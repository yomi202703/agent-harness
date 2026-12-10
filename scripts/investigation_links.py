from __future__ import annotations

from contextlib import ExitStack, contextmanager
import fcntl
import json
import os
from pathlib import Path
from typing import NamedTuple

import investigate as I
import investigation_states as states
import records

RECORD = "links.json"
LOCK = "links.lock"
WAITED_FOR = ("draft", "in a lane")
REPOSITORIES = Path("_dev/farm/repositories")
TAKEN_BACK = object()


class LinksError(I.Refused):
    pass


class Foreign(NamedTuple):
    root: str
    name: str


def ref_of(entry):
    return Foreign(entry["root"], entry["name"]) if isinstance(entry, dict) else entry


def raw_of(ref):
    return {"root": ref.root, "name": ref.name} if isinstance(ref, Foreign) else ref


def name_of(ref) -> str:
    return ref.name if isinstance(ref, Foreign) else ref


def shown_ref(ref):
    return {"name": ref.name, "repository": ref.root} if isinstance(ref, Foreign) else ref


def display(ref) -> str:
    return f"{ref.name} of the repository {ref.root}" if isinstance(ref, Foreign) else ref


def spec_text(ref) -> str:
    return (f"docs/specs/{ref.name}.md of the repository {ref.root}" if isinstance(ref, Foreign)
            else f"docs/specs/{ref}.md")


def place(root: Path, ref) -> tuple[Path, str]:
    if isinstance(ref, Foreign):
        return Path(os.path.realpath(ref.root)), ref.name
    return root, ref




def stat_of(path):
    try:
        return os.stat(path)
    except OSError:
        return None


def served_file() -> Path:
    return records.main_checkout(I.ROOT) / REPOSITORIES


def served_lines() -> list[str]:
    try:
        text = served_file().read_text()
    except FileNotFoundError:
        return []
    return [line.strip() for line in text.split("\n")[:-1] if line.strip()]


def served(root) -> str | None:
    wanted = stat_of(root)
    if wanted is None:
        return None
    for line in served_lines():
        found = stat_of(line)
        if found is not None and os.path.samestat(found, wanted):
            return line
    return None


def same_root(first, second) -> bool:
    if str(first) == str(second):
        return True
    one, two = stat_of(first), stat_of(second)
    return one is not None and two is not None and os.path.samestat(one, two)


def same_ref(first, second) -> bool:
    if isinstance(first, Foreign) and isinstance(second, Foreign):
        return first.name == second.name and same_root(first.root, second.root)
    return isinstance(first, str) and first == second


class Across(NamedTuple):
    own: Path
    own_stat: os.stat_result
    other: Path
    other_stat: os.stat_result
    own_line: str
    other_line: str


def across(root: Path, given: str) -> Across:
    try:
        wanted = os.stat(given)
    except OSError as error:
        raise I.Refused(f"--repository {given}: the root cannot be read: {error}") from error
    mine = os.stat(root)
    if os.path.samestat(wanted, mine):
        raise I.Refused(f"--repository {given} is the repository the command runs in, {root}")
    lines = [(line, found) for line in served_lines() if (found := stat_of(line)) is not None]
    other_line = next((line for line, found in lines if os.path.samestat(found, wanted)), None)
    if other_line is None:
        raise I.Refused(f"--repository {given} is not a served repository: no line of {served_file()} is one "
                        "repository with it")
    own_line = next((line for line, found in lines if os.path.samestat(found, mine)), None)
    if own_line is None:
        raise I.Refused(f"the repository the command runs in, {root}, is not a served repository: no line of "
                        f"{served_file()} is one repository with it")
    return Across(root, mine, Path(os.path.realpath(other_line)), wanted, own_line, other_line)




def record_path(root: Path) -> Path:
    return Path(root) / "_dev/explore" / RECORD


def valid_entry(entry) -> None:
    if isinstance(entry, dict):
        if set(entry) != {"root", "name"} or not isinstance(entry["root"], str) or not entry["root"]:
            raise ValueError(f"not an investigation of another repository: {entry!r}")
        I.component(entry["name"])
    else:
        I.component(entry)


def read(root: Path) -> list[dict]:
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
                valid_entry(name)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LinksError(f"the links cannot be read: {path}: {error}") from error
    return found


@contextmanager
def changing(root: Path):
    path = record_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / LOCK).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        links = read(root)
        before = json.dumps(links)
        yield links
        if json.dumps(links) != before:
            I.write_json(path, {"links": links})


class Held(list):

    def of(self, root) -> list[dict]:
        for held, links in self:
            if same_root(held, root):
                return links
        raise LinksError(f"the record of {root} is not held")


@contextmanager
def changing_many(pairs):
    keyed = {}
    for root, found in pairs:
        keyed.setdefault((found.st_dev, found.st_ino), Path(root))
    with ExitStack() as stack:
        held = Held()
        for key in sorted(keyed):
            held.append((keyed[key], stack.enter_context(changing(keyed[key]))))
        yield held


def reading_of(root):
    found = stat_of(root)
    if found is None:
        raise LinksError(f"the root {root} cannot be read")
    return root, found


def matches(link: dict, first, second) -> bool:
    one, two = (ref_of(each) for each in link["names"])
    return (same_ref(one, first) and same_ref(two, second)) or (same_ref(one, second) and same_ref(two, first))


def put(links: list, name, other, first=None) -> None:
    link = next((each for each in links if matches(each, name, other)), None)
    if link is None:
        link = {"names": [raw_of(name), raw_of(other)], "first": None}
        links.append(link)
    if first is TAKEN_BACK:
        link["first"] = None
    elif first is not None:
        link["first"] = raw_of(first)


def add(root: Path, name: str, other: str, first: str | None = None) -> None:
    with changing(root) as links:
        put(links, name, other, TAKEN_BACK if first == "none" else first)


def foreign_roots(links: list, name: str) -> list[Path]:
    return [Path(os.path.realpath(each["root"])) for link in links if name in link["names"]
            for each in link["names"] if isinstance(each, dict)]


def drop_name(root: Path, name: str) -> None:
    found = read(root)
    if not any(name in link["names"] for link in found):
        return
    pairs = [reading_of(root)] + [(each, found_stat) for each in foreign_roots(found, name)
                                  if (found_stat := stat_of(each)) is not None]
    with changing_many(pairs) as held:
        mine = held.of(root)
        for link in mine:
            if name not in link["names"]:
                continue
            for each in link["names"]:
                if isinstance(each, dict) and stat_of(each["root"]) is not None:
                    theirs = held.of(each["root"])
                    theirs[:] = [other for other in theirs if not any(
                        isinstance(entry, dict) and entry["name"] == name and same_root(entry["root"], root)
                        for entry in other["names"])]
        mine[:] = [link for link in mine if name not in link["names"]]


def move_foreign(links: list, mine: str, repository, old: str, new: str) -> None:
    held = next((link for link in links if matches(link, mine, Foreign(str(repository), old))), None)
    if held is None:
        return
    entry = next(each for each in held["names"] if isinstance(each, dict))
    if any(matches(link, mine, Foreign(entry["root"], new)) for link in links):
        links.remove(held)
        return
    renamed = {"root": entry["root"], "name": new}
    held["names"] = [renamed if each is entry else each for each in held["names"]]
    if held["first"] == entry:
        held["first"] = renamed


def partners(root: Path, name: str) -> list[tuple]:
    return [(ref_of(next(each for each in link["names"] if each != name)),
             None if link["first"] is None else ref_of(link["first"]))
            for link in read(root) if name in link["names"]]




def status_of(root: Path, name: str) -> dict | None:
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
    status = status_of(root, name)
    if status is None or states.over(root, name, status):
        return None
    return status


def names(root: Path) -> list[str]:
    return sorted(path.parent.name for path in (Path(root) / "_dev/explore").glob("*/status.json"))


def lane_worktree(root: Path, status: dict) -> Path:
    for lane in records.lanes(root):
        if (lane.get("row_id") == status.get("idea_row") and not lane.get("closed_at")
                and isinstance(lane.get("worktree"), str)):
            return Path(os.path.expanduser(lane["worktree"]))
    return I.worktree_of(status)


def standing(root: Path, name: str) -> tuple[str, Path | None]:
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


def entry(root: Path, ref) -> dict:
    where, name = place(root, ref)
    stands, path = standing(where, name)
    shown = {"name": name, "stands": stands, "spec": str(path) if path else None}
    if isinstance(ref, Foreign):
        shown["repository"] = ref.root
    return shown


def report(root: Path, name: str) -> dict:
    found = partners(root, name)
    if not found and status_of(root, name) is None:
        raise I.Refused(f"no investigation {name!r} exists here")
    linked = []
    for other, first in found:
        shown = entry(root, other)
        linked.append({**shown, "lands_first": None if first is None else shown_ref(first),
                       "waited_for": first == other and shown["stands"] in WAITED_FOR})
    others = []
    for other in names(root):
        if other == name or any(other == each for each, _ in found):
            continue
        try:
            if live(root, other) is not None:
                others.append(entry(root, other))
        except (OSError, ValueError, KeyError):
            continue
    return {"name": name, "linked": linked, "not_linked": others}


def reading(root: Path, name: str) -> list[tuple]:
    return [(other, first, standing(*place(root, other))[0]) for other, first in partners(root, name)]


def waited_in(found: list[tuple]) -> list:
    return [other for other, first, stands in found if first == other and stands in WAITED_FOR]


def waited_for(root: Path, name: str) -> list:
    return waited_in(reading(root, name))


def repository_matches(recorded, landed) -> bool:
    if isinstance(landed, Foreign):
        return isinstance(recorded, str) and same_root(recorded, landed.root)
    return recorded is None


def landing_record(status: dict, landed) -> dict | None:
    return next((each for each in status.get("messages", [])
                 if each["kind"] == "landing" and each.get("spec") == f"docs/specs/{name_of(landed)}.md"
                 and repository_matches(each.get("repository"), landed)), None)


def landing_recorded(status: dict, landed) -> bool:
    return landing_record(status, landed) is not None


def untold_in(found: list[tuple], status: dict) -> list:
    return [other for other, _, stands in found if stands == "landed" and not landing_recorded(status, other)]


def landing_merge(root: Path, landed: str) -> str:
    path = f"docs/specs/{I.component(landed)}.md"
    try:
        added = I.git(root, "log", "--first-parent", "--diff-filter=A", "--format=%H", "HEAD", "--", path).split()
        return added[-1] if added else I.git(root, "rev-parse", "HEAD")
    except I.Refused:
        return "unknown"




def links_command(name: str, script: Path | None = None) -> str:
    return f"python3 {script or states.SCRIPT} links --name {name}"


def link_message(name: str, other: str, repository: str | None = None) -> str:
    named = f"{other} of the repository {repository}" if repository else other
    return (f"[link] Investigation {named} is linked with yours.\n"
            "Read its Spec before you settle something it shares with yours, and change only your own. "
            f"`{states.do(name)} links` shows the linked investigations, which of two lands first and where each "
            "Spec stands" + (", with the repository of one of another repository." if repository else "."))


def landing_message(root: Path, name: str, landed, merge: str) -> str:
    command = f"{records.main_checkout(I.ROOT) / 'scripts/inv'} {name}"
    named = (f"{landed.name} of the repository {landed.root}" if isinstance(landed, Foreign) else landed)
    return (f"[link] The Spec of investigation {named}, linked with yours, has landed in merge {merge}.\n"
            "Check whether your Spec still agrees with main as it is now. Before its adoption, act on the landing "
            "and tell the owner what you did; the owner's `/inv adopt` in this tab then starts the adoption. Once "
            f"its adoption has begun, change it only through `{command} amend --spec FILE --words TEXT`, on the "
            "owner's words.")


def worker_text(root: Path, name: str) -> str:
    try:
        found = [(entry(root, other), first) for other, first in partners(root, name)]
    except (OSError, ValueError, KeyError) as error:
        return f"\nLinked Specs: the links could not be read: {error}\n"
    if not found:
        return ""
    lines = []
    for each, first in found:
        order = f"; of the two, {name_of(first)} lands first" if first else ""
        where = f", {each['spec']}" if each["spec"] else ""
        repository = f" (of the repository {each['repository']})" if "repository" in each else ""
        lines.append(f"- {each['name']}{repository}: {each['stands']}{where}{order}\n")
    return (f"\nLinked Specs. Your Spec, {name}, is linked with these; this is where each stood when this text was "
            "made:\n" + "".join(lines)
            + f"A Spec may have moved on since: `{links_command(name)}` prints where it stands now. The linked Specs "
              "are there to be read, above all for what your own Spec needs of another part. Implement only your own "
              "Spec. A draft can still change.\n")




def link(args, root: Path) -> dict:
    name, other = I.component(args.name), I.component(args.other)
    if getattr(args, "repository", None) is not None:
        return link_across(args, root, name, other)
    if name == other:
        raise I.Refused("an investigation is not linked with itself")
    if args.first not in (None, name, other, "none"):
        raise I.Refused(f"--first takes {name}, {other} or none, not {args.first!r}")
    read(root)
    for each in (name, other):
        if live(root, each) is None:
            raise I.Refused(f"investigation {each!r} does not exist or has ended")
    directory = I.run_path(root, other)
    with I.accepting(directory):
        status = live(root, other)
        if status is None:
            raise I.Refused(f"investigation {other!r} does not exist or has ended")
        states.hand_over_watch(root, other)
        add(root, name, other, args.first)
        states.add_message(directory, status, "link", link_message(other, name), **{"with": name})
        I.write_json(directory / "status.json", status)
    first = next(first for each, first in partners(root, name) if each == other)
    return {"name": name, "with": other, "lands_first": first, "message": link_message(name, other)}


def link_across(args, root: Path, name: str, other: str) -> dict:
    if args.first not in (None, name, other, "none"):
        raise I.Refused(f"--first takes {name}, {other} or none, not {args.first!r}")
    if args.first not in (None, "none") and name == other:
        raise I.Refused(f"--first {args.first} cannot tell the two investigations apart as both are named "
                        f"{name}, so give --first none or no --first")
    both = across(root, args.repository)
    read(both.own)
    read(both.other)
    for where, each in ((both.own, name), (both.other, other)):
        if live(where, each) is None:
            raise I.Refused(f"investigation {each!r} of {where} does not exist or has ended")
    theirs = Foreign(both.other_line, other)
    mine = Foreign(both.own_line, name)
    if args.first is None:
        order_here = order_there = None
    elif args.first == "none":
        order_here = order_there = TAKEN_BACK
    else:
        order_here, order_there = (name, mine) if args.first == name else (theirs, other)
    directory = I.run_path(both.other, other)
    with I.accepting(directory):
        status = live(both.other, other)
        if status is None:
            raise I.Refused(f"investigation {other!r} of {both.other} does not exist or has ended")
        states.hand_over_watch(both.other, other)
        with changing_many([(both.own, both.own_stat), (both.other, both.other_stat)]) as held:
            put(held.of(both.own), name, theirs, order_here)
            put(held.of(both.other), other, mine, order_there)
        states.add_message(directory, status, "link", link_message(other, name, both.own_line),
                           **{"with": name, "repository": both.own_line})
        I.write_json(directory / "status.json", status)
    first = next(first for each, first in partners(root, name) if each == theirs)
    return {"name": name, "with": other, "repository": both.other_line,
            "lands_first": None if first is None else shown_ref(first),
            "message": link_message(name, other, both.other_line)}


def links(args, root: Path) -> dict:
    return report(root, I.component(args.name))




def tell_landing(root: Path, name: str, landed, lane: str, merge: str) -> None:
    directory = I.run_path(root, name)
    with I.investigation_lock.locked(directory, missing_ok=True) as held:
        if held is None or (directory / I.investigation_lock.ENDING).exists():
            return
        status = live(root, name)
        if status is None:
            return
        kept = landing_record(status, landed)
        if kept is None:
            states.add_landing(root, name, directory, status, landed, lane, merge)
            I.write_json(directory / "status.json", status)
        elif kept["state"] == "ended":
            return
        states.hand_over_watch(root, name)


def tell_landed(root: Path, landed: str, lane: str, merge: str, unserved: list) -> list[str]:
    spec = f"docs/specs/{landed}.md"
    try:
        linked = [other for other, _ in partners(root, landed)]
    except (OSError, ValueError, KeyError) as error:
        return [f"{spec} has landed, and no linked investigation was told: {error}"]
    problems = []
    for other in linked:
        try:
            if isinstance(other, Foreign):
                found = stat_of(other.root)
                if found is None:
                    why = f"the root {other.root} cannot be read"
                elif served(other.root) is None:
                    why = f"the repository {other.root} is no longer a served repository"
                else:
                    why = None
                if why:
                    line = (f"{spec} has landed, and investigation {other.name}, linked with it, of {other.root} "
                            f"was not told: {why}")
                    unserved.append(line)
                    continue
                where, other_name = place(root, other)
                tell_landing(where, other_name, Foreign(served(root) or str(root), landed), lane, merge)
            else:
                tell_landing(root, other, landed, lane, merge)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
            problems.append(f"{spec} has landed, and investigation {name_of(other)} was not told: {error}")
    return problems
