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
REPOSITORIES = Path("_dev/farm/repositories")


class LinksError(I.Refused):
    pass


class Foreign(NamedTuple):
    root: str
    name: str


def ref_of(entry):
    return Foreign(entry["root"], entry["name"]) if isinstance(entry, dict) else entry


def raw_of(ref):
    return {"root": ref.root, "name": ref.name} if isinstance(ref, Foreign) else ref


def display(ref) -> str:
    return f"{ref.name} of the repository {ref.root}" if isinstance(ref, Foreign) else ref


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
            if not isinstance(names, list) or len(names) != 2 or names[0] == names[1]:
                raise ValueError(f"not a link of two names: {link!r}")
            link.pop("first", None)
            for name in names:
                valid_entry(name)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LinksError(f"the links cannot be read: {path}: {error}") from error
    return found


def has_order(path: Path) -> bool:
    try:
        return any("first" in link for link in json.loads(path.read_text(encoding="utf-8")).get("links", []))
    except (OSError, ValueError, AttributeError, TypeError):
        return False


@contextmanager
def changing(root: Path):
    path = record_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / LOCK).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        links = read(root)
        before = json.dumps(links)
        yield links
        if json.dumps(links) != before or has_order(path):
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


def put(links: list, name, other) -> None:
    if not any(matches(each, name, other) for each in links):
        links.append({"names": [raw_of(name), raw_of(other)]})


def add(root: Path, name: str, other: str) -> None:
    with changing(root) as links:
        put(links, name, other)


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


def drop_order(root: Path) -> None:
    if has_order(record_path(root)):
        with changing(root):
            pass


def partners(root: Path, name: str) -> list:
    drop_order(root)
    return [ref_of(next(each for each in link["names"] if each != name))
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
    linked = [entry(root, other) for other in found]
    others = []
    for other in names(root):
        if other == name or other in found:
            continue
        try:
            if live(root, other) is not None:
                others.append(entry(root, other))
        except (OSError, ValueError, KeyError):
            continue
    return {"name": name, "linked": linked, "not_linked": others}


def links_command(name: str, script: Path | None = None) -> str:
    return f"python3 {script or states.SCRIPT} links --name {name}"


def link_text(name: str, other: str) -> str:
    return (f"Investigation {other} is linked with yours: its agent and yours reach each other on the board. Read its "
            "Spec before you settle something it shares with yours, and change only your own. "
            f"`{states.do(name)} links` shows the linked investigations.")


def worker_text(root: Path, name: str) -> str:
    try:
        found = [entry(root, other) for other in partners(root, name)]
    except (OSError, ValueError, KeyError) as error:
        return f"\nLinked Specs: the links could not be read: {error}\n"
    if not found:
        return ""
    lines = []
    for each in found:
        where = f", {each['spec']}" if each["spec"] else ""
        repository = f" (of the repository {each['repository']})" if "repository" in each else ""
        lines.append(f"- {each['name']}{repository}: {each['stands']}{where}\n")
    return (f"\nLinked Specs. Your Spec, {name}, is linked with these; this is where each stood when this text was "
            "made:\n" + "".join(lines)
            + f"A Spec may have moved on since: `{links_command(name)}` prints where it stands now. The linked Specs "
              "are there to be read, above all for what your own Spec needs of another part. Implement only your own "
              "Spec. A draft can still change.\n")




def links(args, root: Path) -> dict:
    return report(root, I.component(args.name))
