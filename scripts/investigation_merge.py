"""The merge of investigation OTHER into NAME (docs/specs/inv-toolkit.md item 7).

`scripts/inv NAME merge --with OTHER`, run by NAME's agent after the owner's
`/inv merge OTHER` in its tab, hands the merge to the Supervisor, which carries
it out as a step of its own (`investigate.py merge-step`) and reports it to the
agent as a kept message. The step goes through STEPS in order; one that fails
stops the merge, and the report says what was done and what was not.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import investigate as I
import investigation_links as links
import investigation_states as states
import investigation_tools as T
import records

STEPS = ("copy", "rows", "follow-ups", "links", "end", "tell")
WHAT = {"copy": "copy OTHER's draft Spec, brief.md and references/ into _dev/explore/NAME/merged/OTHER/",
        "rows": "merge the two idea rows into one new idea row that NAME holds",
        "follow-ups": "move the follow-up rows of OTHER to NAME",
        "links": "move the links of OTHER to NAME",
        "end": "end OTHER and remove its material",
        "tell": "tell OTHER's main session"}
ROW_MATERIAL = I.ROOT / "harness/farm/row_material.py"


def merge(args, root: Path) -> dict:
    """The agent's command: refused, changing nothing, unless the owner has
    allowed it and the two can be merged; otherwise handed to the Supervisor."""
    name, other = I.component(args.name), I.component(args.other)
    if name == other:
        raise T.Refused("an investigation is not merged into itself")
    found = {}
    for each in (name, other):
        status = links.status_of(root, each)
        if status is None:
            raise T.Refused(f"investigation {each!r} does not exist here")
        now = states.current(root, each, status)
        if now not in ("escalation", "checking"):
            raise T.Refused(f"investigation {each} is {states.SHOWN.get(now, now)}, and a merge takes two "
                            "investigations in discussing or discussed")
        found[each] = status
    rows = {found[name].get("idea_row"), found[other].get("idea_row")}
    if len(rows) != 2 or None in rows:
        raise T.Refused(f"investigations {name} and {other} share an idea row")
    for third in links.names(root):
        if third in (name, other):
            continue
        held = links.live(root, third)
        if held is not None and held.get("idea_row") in rows:
            raise T.Refused(f"investigation {third}, which has not ended, holds the idea row {held['idea_row']} of "
                            f"{name if held['idea_row'] == found[name].get('idea_row') else other}")
    directory = I.run_path(root, name)
    with I.accepting_bare(directory):
        status = I.read_json(directory / "status.json")
        T.gate(name, status, "merge", other)
        states.hand_over(dict(kind="inv-merge", repository=str(root), investigation=name, other=other,
                              **states.origin(root, status)))
        if T.take(status, "merge", other):
            I.write_json(directory / "status.json", status)
    return {"name": name, "with": other,
            "note": "handed to the Supervisor, which carries the merge out and reports it to you as a message"}


# ---------------------------------------------------------------- the step


class Merge:
    def __init__(self, root: Path, name: str, other: str):
        self.root, self.name, self.other = root, name, other
        self.directory, self.other_dir = I.run_path(root, name), I.run_path(root, other)
        self.lines: list[str] = []
        self.done: list[str] = []
        self.gain: tuple[str, list] = ("", [])

    def run(self) -> dict:
        self.status = I.read_json(self.directory / "status.json")
        self.other_status = I.read_json(self.other_dir / "status.json")
        failed = None
        for step in STEPS:
            try:
                getattr(self, "step_" + step.replace("-", "_"))()
            except Exception as error:  # A step that fails stops the merge.
                failed = (step, f"{type(error).__name__}: {error}")
                break
            self.done.append(step)
        self.report(failed)
        return {"name": self.name, "with": self.other, "done": self.done,
                "failed": None if failed is None else {"step": failed[0], "error": failed[1]}}

    def what(self, step: str) -> str:
        return WHAT[step].replace("OTHER", self.other).replace("NAME", self.name)

    # ---- the steps

    def step_copy(self):
        target = self.directory / "merged" / self.other
        target.mkdir(parents=True, exist_ok=True)
        copied = []
        draft = states.spec_file(self.root, self.other, self.other_status)
        for source, as_name in ((draft, f"{self.other}.md"), (self.other_dir / "brief.md", "brief.md")):
            if source.is_file():
                shutil.copy2(source, target / as_name)
                copied.append(as_name)
        if (self.other_dir / "references").is_dir():
            shutil.copytree(self.other_dir / "references", target / "references", dirs_exist_ok=True)
            copied.append("references/")
        relative = target.relative_to(self.root).as_posix()
        self.lines.append(f"- Copied into {relative}/: {', '.join(copied) or 'nothing, as OTHER held none of them'}.")

    def step_rows(self):
        import todo_v3
        kept, merged = self.status["idea_row"], self.other_status["idea_row"]
        before = self.status

        def taken(identity):
            every = records.row_states(self.root)
            latest = {row: found[-1][1] for row, found in every.items()}
            newest_name, newest = every[identity][-1]
            known = states.known_state(every.get(kept, []), before) if every.get(kept) else None
            self.gain = states.gain_between(known or {}, newest, latest)
            # NAME holds the new row before the two rows end, so nothing of it
            # ends or is removed.
            with I.accepting_bare(self.directory):
                status = I.read_json(self.directory / "status.json")
                status.update(idea_row=identity, row_state=newest_name)
                I.write_json(self.directory / "status.json", status)
                self.status = status

        identity = todo_v3.merge_investigated(self.root, kept, merged, taken)
        text, failures = self.gain
        line = (f"- Your idea row is now {identity}, merged from {kept} (yours) and {merged} ({self.other}'s); each "
                f"of the two has ended, `Merged into {identity}`.")
        if text:
            line += f" It holds beyond what you knew of your row:\n\n{text}\n"
        if failures:
            named = states.row_message(self.root, self.name, identity, "", failures).split("\n\n", 1)[-1]
            line += f"\n{named}\n"
        self.lines.append(line)

    def step_follow_ups(self):
        import todo_v3
        moved, left = [], []
        entries = self.other_status.get("follow_ups", [])
        if entries:
            with I.accepting_bare(self.directory):
                status = I.read_json(self.directory / "status.json")
                known = {entry["id"] for entry in status.get("follow_ups", [])}
                added = [entry for entry in entries if entry["id"] not in known]
                status["follow_ups"] = [*status.get("follow_ups", []), *added]
                path = states.spec_file(self.root, self.name, status)
                text = path.read_text(encoding="utf-8")
                for entry in added:
                    text = states.write_item(text, entry["id"], entry["text"], None)
                path.write_text(text, encoding="utf-8")
                I.write_json(self.directory / "status.json", status)
                self.status = status
        piece = (f"Investigation {self.other} was merged into investigation {self.name}: what this row leans on is to "
                 f"be read in docs/specs/{self.name}.md.")
        for entry in entries:
            try:
                todo_v3.add(self.root, entry["id"], piece)
                moved.append(entry["id"])
            except todo_v3.V3Error as error:
                left.append(f"{entry['id']} ({self.row_standing(entry['id'])}: {error})")
        if entries:
            self.lines.append(f"- The follow-up rows of {self.other} are now yours, each an item of your "
                              f"`## Follow-ups`: {', '.join(e['id'] for e in entries)}. Bring into your Spec what they "
                              "lean on." + (f" Left as they are: {'; '.join(left)}." if left else ""))
        else:
            self.lines.append(f"- {self.other} recorded no follow-up row.")

    def row_standing(self, identity: str) -> str:
        row = next((r for r in records.current_rows(self.root) if r.get("id") == identity), {})
        status = row.get("status", "not a row of the main checkout")
        return f"{status}, {row['reason']}" if row.get("reason") else status

    def step_links(self):
        moved, stayed, thirds = [], [], []
        # Every record that holds a link of OTHER is held, so that a link with an
        # investigation of another repository is moved in both.
        roots = [(self.root, os.stat(self.root))]
        for third in links.foreign_roots(links.read(self.root), self.other):
            found = links.stat_of(third)
            if found is None:
                raise links.LinksError(f"the root {third} of a repository linked with {self.other} cannot be read")
            roots.append((third, found))
        with links.changing_many(roots) as held:
            mine = held.of(self.root)
            kept = []
            for link in mine:
                if self.other not in link["names"]:
                    kept.append(link)
                    continue
                third = links.ref_of(next(each for each in link["names"] if each != self.other))
                if third == self.name:
                    continue  # The link of NAME and OTHER goes.
                thirds.append(third)
                across = isinstance(third, links.Foreign)
                if across:
                    # The record of the other repository follows, whatever happens to this one's.
                    links.move_foreign(held.of(third.root), third.name, self.root, self.other, self.name)
                if any(links.matches(each, self.name, third) for each in mine):
                    stayed.append(third)
                    continue
                first = link["first"]
                kept.append({"names": [self.name if each == self.other else each for each in link["names"]],
                             "first": self.name if first == self.other else first})
                moved.append(third)
            mine[:] = kept
        for third in thirds:
            where, other_name = links.place(self.root, third)
            directory = I.run_path(where, other_name)
            repository = None
            if isinstance(third, links.Foreign):
                repository = links.served(self.root) or str(self.root)
            named = f" of the repository {repository}" if repository else ""
            with I.investigation_lock.locked(directory, missing_ok=True) as locked:
                status = links.live(where, other_name) if locked is not None else None
                if status is None:
                    continue
                states.add_message(directory, status, "merge", (
                    f"[merge] Investigation {self.other}{named}, linked with yours, was merged into investigation "
                    f"{self.name}{named}. The link with {self.other} is now one with {self.name}. "
                    f"`{states.do(other_name)} links` shows the linked investigations."))
                I.write_json(directory / "status.json", status)
            states.hand_over_watch(where, other_name)
        said = []
        if moved:
            said.append(f"now linked with yours in its place: {', '.join(map(links.display, moved))}")
        if stayed:
            said.append(f"already linked with yours, which stays as it is: {', '.join(map(links.display, stayed))}")
        self.lines.append(f"- Links of {self.other}: " + ("; ".join(said) if said else "none but yours, which goes")
                          + ".")

    def step_end(self):
        # OTHER's row has ended; its material goes as a dropped row's does
        # (item 7). Following main after the rows landed may have removed it
        # already, which `remove` then finds nothing left of.
        if self.other_dir.is_dir():
            with I.accepting_bare(self.other_dir):
                status = I.read_json(self.other_dir / "status.json")
                states.end_messages(status)
                status["agent_state"] = "ended"
                I.write_json(self.other_dir / "status.json", status)
        done = subprocess.run([sys.executable, str(ROW_MATERIAL), "remove", "--repo", str(self.root),
                               "--row", self.other_status["idea_row"]],
                              cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if done.returncode or self.other_dir.exists():
            raise RuntimeError(f"row_material.py remove exited {done.returncode}: "
                               f"{(done.stdout + done.stderr).strip()[-1500:]}")
        self.lines.append(f"- Investigation {self.other} has ended and its material is removed, as for a dropped "
                          "row.")

    def step_tell(self):
        who = states.origin(self.root, self.other_status)
        if not who:
            self.lines.append(f"- {self.other} had no main session to tell.")
            return
        states.hand_over(dict(kind="notice", repository=str(self.root), text=(
            f"Investigation {self.other} was merged into investigation {self.name}, on the owner's `/inv merge "
            f"{self.other}` in the tab of {self.name}'s agent; {self.other} has ended."), **who))
        self.lines.append(f"- {self.other}'s main session was told.")

    # ---- the report

    def report(self, failed):
        if failed is None:
            text = (f"[merge] Investigation {self.other} was merged into yours.\n" + "\n".join(self.lines)
                    + f"\nWith the owner, bring into your Spec what of the copied draft belongs there.")
        else:
            step, error = failed
            undone = [s for s in STEPS if s not in self.done]
            text = (f"[merge] The merge of investigation {self.other} into yours stopped: the step to "
                    f"{self.what(step)} failed: {error}\n"
                    + ("Done:\n" + "\n".join(self.lines) + "\n" if self.lines else "Nothing was done.\n")
                    + "Not done:\n" + "".join(f"- {self.what(s)}\n" for s in undone))
        with I.accepting_bare(self.directory):
            status = I.read_json(self.directory / "status.json")
            states.add_message(self.directory, status, "merge", text)
            I.write_json(self.directory / "status.json", status)
        states.hand_over_watch(self.root, self.name)


def merge_step(args, root: Path) -> dict:
    """The Supervisor's step of the merge."""
    return Merge(root, I.component(args.name), I.component(args.other)).run()
