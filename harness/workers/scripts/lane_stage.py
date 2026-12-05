"""What a lane with a kept agent adds to a round (docs/specs/keep-investigate.md
items 3 to 5, 7 and 15; rows T1 to T14, T19 and T21).

round.py calls these. A round that must stop before its PR opens holds
`lane_stop` in its record, which the Supervisor turns into an item; the answer
to that item takes the same round up again with `round.py --go-on`. A lane with
no kept record has no stage here: every function then changes nothing.
"""
from __future__ import annotations

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _path in (ROOT / "scripts", ROOT / "harness/farm"):
    if str(_path) not in sys.path:
        sys.path.append(str(_path))
import _spec as S  # noqa: E402
import kept  # noqa: E402
import lane_tests as T  # noqa: E402


def lane(args) -> tuple[Path, dict | None]:
    """(the main checkout, the lane's kept record or None)."""
    main = S.V3.records.main_checkout(Path(args.worktree))
    name = getattr(args, "lane", None)
    data = kept.load(main, name) if name else None
    return main, (None if data and data.get("closed") else data)


def git(worktree, *argv) -> str:
    return T.git(Path(worktree), *argv)


def restore_if_marked(args) -> None:
    """After a run was killed or the owner was shown the work, put the worktree
    back before anything else."""
    main, data = lane(args)
    if data and data.get("restore"):
        T.restore(Path(args.worktree))
        with kept.locked(main, args.lane) as current:
            current["restore"] = False


def place_references(args) -> None:
    main, data = lane(args)
    if data:
        T.place_references(main, data["investigation"], Path(args.worktree))


# ------------------------------------------------------------- amendments


def amendment_count(args) -> int:
    _, data = lane(args)
    return len(data["amendments"]) if data else 0


def amendment_text(amendments: list[dict]) -> str:
    """What a worker is told of the amendments of its lane's Spec."""
    if not amendments:
        return ""
    parts = ["The owner amended the Spec while the lane ran. The Spec in the worktree is the amended one; "
             "work to it. Each amendment, with the owner's words:"]
    for entry in amendments:
        parts.append(f"- commit {entry['commit'][:12]}, owner: {entry['words']}\n{entry.get('difference', '')}")
    return "\n".join(parts) + "\n"


def told(args) -> str:
    _, data = lane(args)
    return amendment_text(data["amendments"]) if data else ""


def amendment_item(entry: dict) -> dict:
    return {"source": "amendment", "amendment": entry["commit"],
            "finding": f"the Spec was amended in {entry['commit'][:12]} on the owner's words 「{entry['words']}」; "
                       "make the work meet the amended Spec"}


def judge_amendments(args, record, items: list, previous_rows: list) -> None:
    """An amendment is an open item until a fixing reviewer that started after
    it has reported."""
    _, data = lane(args)
    if not data or not data["amendments"]:
        return
    seen = record["reviewer"].get("amendments", 0)
    reported = {entry["commit"] for entry in data["amendments"][:seen]}
    closed = record.setdefault("closed_items", [])
    for row in previous_rows:
        if row.get("source") == "amendment" and row.get("amendment") in reported:
            closed.append({"id": row["id"], "disposition": "fixed", "reason": "a later fixing reviewer reported"})
    items.extend(amendment_item(entry) for entry in data["amendments"][seen:])


def note_returned(args, record, previous_rows: list) -> None:
    """A lane test the reviewer returned as wrong (item 5)."""
    main, data = lane(args)
    if not data:
        return
    tests = {row["id"]: row.get("test") for row in previous_rows if row.get("source") == "lane-test"}
    returned = {tests[c["id"]]: c["reason"] for c in record.get("closed_items", [])
                if c["id"] in tests and c["disposition"] in ("wrong", "out of scope")}
    if returned:
        with kept.locked(main, args.lane) as current:
            current["returned"].update(returned)


# ---------------------------------------------------------- the lane's stop


def stop(args, record, data, kind: str, why: str, amended_from: int | None = None) -> None:
    """Mark the round as stopped before its PR opens. `amended_from` is the count
    of amendments at the stop this one follows, so one made since still counts
    (row T4)."""
    commit = record["judged_commit"]
    name = data["investigation"]
    script = ROOT / "scripts/investigate.py"
    tests = Path("_dev/explore") / name / "lane-tests"
    earlier = kept.is_earlier(Path(args.worktree), name)
    if kind == kept.TESTS:
        text = (f"Lane {args.lane} stopped before its PR opens, at commit {commit[:12]}: {why}\n"
                f"The lane tests are in {tests}/ of the main checkout; run them with `python3 {script} lane-tests "
                f"--name {name}` and sort each failure before you answer. "
                + ("" if earlier else kept.TESTS_ASK + " ")
                + "A session that has this item in the agent's place asks the owner whether to make the tests "
                  "there or to open the PR without them, and "
                + ("leaves a tests.json either way, an empty one with its reason." if earlier else
                   "tells the owner which `Test:` items would then be checked by no lane test; when the owner "
                   "chooses to go without, it leaves an empty list in tests.json with the owner's choice as its "
                   "reason, and otherwise it leaves the tests made as asked."))
    elif kind == kept.LOOK:
        text = (f"Lane {args.lane} stopped before its PR opens, at commit {commit[:12]}: {why}\n"
                f"Show the owner the work from the lane worktree {args.worktree}, beside the references, and end "
                f"what you started. When the owner accepts it, run `python3 {script} accept --name {name} --words "
                "TEXT`, TEXT being the owner's words, then answer.")
    else:
        text = (f"Lane {args.lane} stopped for the correction of the Spec that was asked for: run `python3 {script} "
                f"amend --name {name} --spec FILE --words TEXT` again, "
                + ("bring the lane tests into line, then answer." if earlier else kept.INTO_LINE + ", then answer."))
    record["lane_stop"] = {"kind": kind, "text": text, "commit": commit}
    with kept.locked(args_main(args), args.lane) as current:
        hold = dict(commit=commit, tests=T.digest(args_main(args), name),
                    amendments=len(current["amendments"]) if amended_from is None else amended_from)
        if kind == kept.CORRECTION:
            current["stop"] = "stopped"
            current["correction"] = hold
            return
        current["hold"] = hold
        current["tests"] = "shown" if kind == kept.LOOK else "asked"
        if kind == kept.LOOK:
            # The owner is shown the work from the worktree.
            current["restore"] = True


def args_main(args) -> Path:
    return S.V3.records.main_checkout(Path(args.worktree))


def judged_spec(args, name: str) -> str | None:
    import investigation_states
    return investigation_states.judged_list(git(args.worktree, "show", f"HEAD:docs/specs/{name}.md"))


def script_merge(worktree, commit: str, parents: list[str]) -> bool:
    """A merge of main that a script made without a conflict."""
    if len(parents) != 2:
        return False
    if not git(worktree, "log", "-1", "--format=%s", commit).startswith("farm:"):
        return False
    try:
        merged = git(worktree, "merge-tree", "--write-tree", *parents).split()[0]
    except ValueError:  # The parents conflict: no script made this merge.
        return False
    return merged == git(worktree, "rev-parse", f"{commit}^{{tree}}").strip()


def look_due(args, data) -> str | None:
    """Why the owner is to look at the work now (item 15), or None."""
    name = data["investigation"]
    listed = judged_spec(args, name)
    if listed is None:
        return None
    if not data["accepted"]:
        return "the Spec names what the owner judges, and the owner has accepted no commit of the lane"
    last = data["accepted"][-1]
    if last.get("judged") != listed:
        return "what the Spec leaves to the owner's eye differs from that of the last accepted commit"
    amended = {entry["commit"] for entry in data["amendments"]}
    spec = f"docs/specs/{name}.md"
    for line in git(args.worktree, "rev-list", "--first-parent", "--parents", f"{last['commit']}..HEAD").splitlines():
        commit, *parents = line.split()
        if commit in amended or script_merge(args.worktree, commit, parents):
            continue
        changed = git(args.worktree, "diff", "--name-only", f"{commit}^1", commit).split("\n")
        if any(path and path != spec for path in changed):
            return f"commit {commit[:12]} since the last accepted one changes the work"
    return None


def number(record, items: list) -> list:
    for index, item in enumerate(items, 1):
        item["id"] = f"{record['loop_round']}:{index}"
    return items


def open_items(record, items: list) -> None:
    """End the round with these open items."""
    record["open_items"] = number(record, items)
    record["done"] = False
    record["verdict"] = "changes-needed"


def tested(args, record, main, data) -> None:
    """A ready round in the state `made` (rows T6 to T10)."""
    name = data["investigation"]
    _, _, problems = T.load(main, name)
    if problems:
        return stop(args, record, data, kept.TESTS, "tests.json is missing or breaks the form: "
                    + "; ".join(problems))
    with kept.locked(main, args.lane) as current:
        current["tests"], current["hold"], current["restore"] = "made", None, True
    results = T.run(main, name, Path(args.worktree))
    with kept.locked(main, args.lane) as current:
        current["restore"] = False
    record["lane_tests"] = [{k: r[k] for k in ("id", "passed", "exit")} for r in results]
    failed = [r for r in results if not r["passed"]]
    if failed:
        returned = {r["id"]: data["returned"][r["id"]] for r in failed if r["id"] in data["returned"]}
        if returned:
            reasons = "\n".join(f"the reviewer returned {identity}: {why}" for identity, why in returned.items())
            return stop(args, record, data, kept.TESTS,
                        f"a failed lane test the reviewer returned is to be sorted.\n{reasons}\n{T.summary(results)}")
        return open_items(record, [{"source": "lane-test", "test": r["id"],
                                    "finding": T.finding(r, record["judged_commit"]), "output": r["output"]}
                                   for r in failed])
    due = look_due(args, data)
    if due:
        stop(args, record, data, kept.LOOK, due)


def end_of_round(args, record) -> None:
    """Called once a round is judged, before a PR would open."""
    main, data = lane(args)
    if not data:
        return
    record.pop("lane_stop", None)
    if T.merge_head(Path(args.worktree)):
        # No stop while a merge is in progress: a wanted correction stays wanted,
        # and nothing here resets the worktree under the merge.
        return
    if data["stop"] == "wanted":
        return stop(args, record, data, kept.CORRECTION, "a correction of the Spec is wanted")
    if not record.get("done"):
        return
    if data["tests"] == "none":
        return stop(args, record, data, kept.TESTS, "the round is ready; make the lane tests")
    tested(args, record, main, data)


def go_on(args, record) -> None:
    """The item of the round's stop is answered: rows T3 to T5, T11 to T14 and
    T22."""
    main, data = lane(args)
    stopped = record.get("lane_stop")
    if not data or not stopped:
        raise ValueError("the last round did not stop for its lane's kept agent")
    hold = data["correction"] if stopped["kind"] == kept.CORRECTION else data["hold"]
    amended = data["amendments"][hold["amendments"]:]
    if not amended and git(args.worktree, "rev-parse", "HEAD").strip() != record["judged_commit"]:
        raise ValueError(f"the lane moved from {record['judged_commit'][:12]} while it was stopped")
    restore_if_marked(args)
    record.pop("lane_stop")
    record["gone_on"] = record.get("gone_on", 0) + 1
    if stopped["kind"] == kept.CORRECTION:
        if amended:  # T21: beside what the round already left open.
            return open_items(record, record.get("open_items", []) + [amendment_item(e) for e in amended])
        end_of_round(args, record)  # T22
        return
    if stopped["kind"] == kept.TESTS:
        _, _, problems = T.load(main, data["investigation"])
        if problems:  # T3
            return stop(args, record, data, kept.TESTS, "tests.json is missing or breaks the form: "
                        + "; ".join(problems), hold["amendments"])
    if amended:  # T4, T11
        with kept.locked(main, args.lane) as current:
            current["tests"], current["hold"], current["returned"] = "made", None, {}
        return open_items(record, [amendment_item(entry) for entry in amended])
    if stopped["kind"] == kept.TESTS:  # T5
        with kept.locked(main, args.lane) as current:
            current["returned"] = {}
        data["returned"] = {}
        return tested(args, record, main, data)
    if T.digest(main, data["investigation"]) != hold["tests"]:  # T12
        return tested(args, record, main, data)
    if data["accepted"] and data["accepted"][-1]["commit"] == hold["commit"]:  # T13
        T.restore(Path(args.worktree))
        with kept.locked(main, args.lane) as current:
            current["tests"], current["hold"], current["restore"] = "made", None, False
        return
    stop(args, record, data, kept.LOOK, "the work is neither accepted nor the Spec amended")  # T14
