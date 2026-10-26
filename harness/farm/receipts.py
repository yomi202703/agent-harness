#!/usr/bin/env python3
"""Do the receipts cover the contract, and do they belong to this tree?

Four things are checked per acceptance entry: a live entry (real-app or
outside state) needs a fresh `--live` receipt, never a reused one; the argv
matches the contract; the exit is 0; and the receipt names the tree. The last
is the one that matters most: a receipt that does not name the tree it
certifies can be reused at a later, broken commit. An empty tree id (which `run.sh` writes when it runs
outside a git repository) never satisfies anything, including another empty
one ── otherwise two unknowns would agree.
"""
from __future__ import annotations

import json
from pathlib import Path


def _load(path: Path) -> dict | str:
    try:
        with path.open(encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as exc:
        return f"cannot be read: {exc}"
    except json.JSONDecodeError as exc:
        return f"is not json: {exc}"


def check_receipts(receipt_dir: Path, expected: list[tuple[str, list[str]]],
                   tree: str, *, live_names=()) -> list[str]:
    issues: list[str] = []
    for name, argv in expected:
        path = receipt_dir / f"{name}.json"
        if not path.is_file():
            issues.append(f"{name}: no receipt at {path}")
            continue
        data = _load(path)
        if isinstance(data, str):
            issues.append(f"{name}: receipt {data}")
            continue
        if name in live_names and (data.get("reused") or not data.get("live")):
            issues.append(f"{name}: live acceptance needs a fresh --live receipt")
            continue
        if data.get("argv") != argv:
            issues.append(
                f"{name}: receipt argv {data.get('argv')!r} is not the contract's "
                f"{argv!r}")
            continue
        code = data.get("exit")
        if code != 0:
            issues.append(f"{name}: receipt records exit {code}")
            continue
        got = data.get("tree")
        if not tree or not got or got != tree:
            issues.append(
                f"{name}: receipt tree {got!r} does not certify {tree!r}")
    return issues


# --- the candidate receipt ------------------------------------------------
#
# A lane receipt certifies the lane tree, and the lane tree is not what lands
# once main has moved since the lane was cut: what lands is the merge of main
# and the lane head (d-ah-20261006-162028, superseded by d-ah-20261021-154854). So landing writes one more receipt,
# for that merge, naming all three things it depends on. A candidate receipt
# whose main is not the main being landed on authorises nothing, which is what
# makes a ready taken against an older main stale rather than ready.

CANDIDATE_FIELDS = ("lane", "main", "lane_head", "tree", "commit", "acceptance",
                    "integrity", "verdict")


def candidate_receipt(lane: str, main: str, lane_head: str, tree: str,
                      commit: str, results: list[dict],
                      integrity: list[str] | tuple[str, ...] = ()) -> dict:
    """The receipt for one candidate. `results` holds one dict per acceptance
    entry with at least name, argv and exit; `integrity` names every way the
    checkout acceptance ran in differed from the candidate tree. The verdict
    is derived, never passed in, so a caller cannot certify a run it did not
    make green, nor a green run on files that are not the candidate's."""
    passed = (bool(results) and all(r.get("exit") == 0 for r in results)
              and not integrity)
    return {"lane": lane, "main": main, "lane_head": lane_head, "tree": tree,
            "commit": commit, "acceptance": results,
            "integrity": list(integrity),
            "verdict": "pass" if passed else "fail"}


def write_candidate(path: Path, receipt: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def check_candidate(path: Path, expected: list[tuple[str, list[str]]],
                    main: str, lane_head: str, tree: str) -> list[str]:
    """Does the candidate receipt at `path` authorise landing `tree` on `main`?

    Every field is compared against what is about to happen, not against what
    the receipt says about itself: main as it is now, the lane head as it is
    now, and the tree of the commit that will become main.
    """
    data = _load(path)
    if isinstance(data, str):
        return [f"candidate receipt {data}"]
    missing = [k for k in CANDIDATE_FIELDS if k not in data]
    if missing:
        return [f"candidate receipt lacks {', '.join(missing)}"]
    issues: list[str] = []
    for key, want in (("main", main), ("lane_head", lane_head), ("tree", tree)):
        got = data.get(key)
        if not want or got != want:
            issues.append(f"candidate receipt {key} {got!r} is not {want!r}")
    ran = {r.get("name"): r for r in data.get("acceptance") or []
           if isinstance(r, dict)}
    for name, argv in expected:
        run = ran.get(name)
        if run is None:
            issues.append(f"candidate receipt has no run of {name}")
        elif run.get("argv") != argv:
            issues.append(f"candidate receipt ran {name} as {run.get('argv')!r}, "
                          f"not the contract's {argv!r}")
        elif run.get("exit") != 0:
            issues.append(f"candidate receipt records {name} exit {run.get('exit')}")
    for problem in data.get("integrity") or []:
        issues.append(f"candidate receipt records a checkout that is not the "
                      f"candidate: {problem}")
    if data.get("verdict") != "pass":
        issues.append(f"candidate receipt verdict is {data.get('verdict')!r}")
    return issues
