#!/usr/bin/env python3
"""One command: capture the declared states, measure inside them, compare.

Two flags ask two different questions and are deliberately not merged.
--compare asks whether an unintended change got in, against a baseline kept
per platform. --replay asks whether the same run reproduces, against the PNGs
a recorded manifest points at.

Exit codes: 0 clean, 1 a state failed or a comparison came back fail or new,
2 the declaration did not validate or Chromium would not start. A warning
never changes the exit code.
"""

import argparse
import json
import pathlib
import platform
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import compare                                            # noqa: E402
import manifest                                           # noqa: E402
import runner                                             # noqa: E402
import sheet                                              # noqa: E402
import states as state_model                              # noqa: E402


def baseline_dir(root, environment):
    """One baseline per platform. A Chromium major bump gets its own set
    rather than turning every state red at once."""
    major = str(environment.get("chromium") or "unknown").split(".")[0]
    return pathlib.Path(root) / f"{platform.system().lower()}-{major}"


def _missing_file_row(name, path):
    """One comparison row when a side's PNG is not on disk."""
    return {"name": name, "verdict": "fail",
            "reason": f"missing file: {path}", "diff_pixels": None,
            "diff_ratio": None, "diff": None, "baseline": None}


def _do_compare(record, run_dir, model, base_root):
    """Compare every captured state against the per-platform baseline."""
    base = baseline_dir(base_root, record["environment"])
    base.mkdir(parents=True, exist_ok=True)
    by_name = {s["name"]: s for s in model["states"]}
    out = []
    for entry in record["captured"]:
        if not entry["file"]:
            out.append({"name": entry["name"], "verdict": "fail",
                        "reason": entry["error"], "diff_pixels": None,
                        "diff_ratio": None, "diff": None, "baseline": None})
            continue
        state = by_name[entry["name"]]
        actual = run_dir / entry["file"]
        golden = base / f"{entry['name']}.png"
        if not actual.is_file():
            out.append(_missing_file_row(entry["name"], actual))
            continue
        if not golden.is_file():
            golden.write_bytes(actual.read_bytes())
            out.append({"name": entry["name"], "verdict": "new", "reason": None,
                        "diff_pixels": None, "diff_ratio": None, "diff": None,
                        "baseline": str(golden)})
            continue
        result = compare.compare_files(
            golden, actual,
            state["compare"]["threshold"], state["compare"]["max_diff_ratio"],
            rects=[tuple(r) for r in entry.get("mask_rects") or []],
            diff_path=run_dir / "diff" / f"{entry['name']}.png")
        result.update({"name": entry["name"], "baseline": str(golden)})
        out.append(result)
    return out


def _do_replay(record, run_dir, model, previous_dir):
    """Compare this run against the PNGs the recorded manifest points at."""
    previous = {e["name"]: e for e in record["replay_of"]["captured"]}
    by_name = {s["name"]: s for s in model["states"]}
    out = []
    for entry in record["captured"]:
        was = previous.get(entry["name"])
        if not entry["file"] or not was or not was["file"]:
            out.append({"name": entry["name"], "verdict": "fail",
                        "reason": "no image on one side", "diff_pixels": None,
                        "diff_ratio": None, "diff": None, "baseline": None})
            continue
        settings = by_name[entry["name"]]["compare"]
        golden = previous_dir / was["file"]
        actual = run_dir / entry["file"]
        if not golden.is_file():
            out.append(_missing_file_row(entry["name"], golden))
            continue
        if not actual.is_file():
            out.append(_missing_file_row(entry["name"], actual))
            continue
        result = compare.compare_files(
            golden, actual,
            settings["threshold"], settings["max_diff_ratio"],
            rects=[tuple(r) for r in entry.get("mask_rects") or []],
            diff_path=run_dir / "diff" / f"{entry['name']}.png")
        result.update({"name": entry["name"], "baseline": str(golden)})
        out.append(result)
    return out


def _report(record):
    for entry in record["captured"]:
        marks = []
        if entry["error"]:
            marks.append(f"ERROR {entry['error']}")
        marks += entry["warnings"]
        note = ("  " + "; ".join(marks)) if marks else ""
        print(f"  {entry['name']:<20} "
              f"{'-' if not entry['file'] else entry['file']}{note}")
    for entry in record.get("compared", []):
        print(f"  {entry['name']:<20} {entry['verdict']}"
              + (f"  ratio {entry['diff_ratio']:.6f}"
                 if entry.get("diff_ratio") is not None else ""))


def _execute(model, run_dir, parallel, compare_root, replay_of=None,
             previous_dir=None):
    try:
        result = runner.run(model, run_dir, parallel=parallel)
    except runner.LaunchError as exc:
        print(exc, file=sys.stderr)
        return 2

    record = {"run_id": run_dir.name,
              "inputs": {"states": {"path": str(model["states_path"]),
                                    "sha256": manifest.sha256_file(model["states_path"])},
                         "assets": result["assets"]},
              "environment": result["environment"],
              "captured": result["captured"],
              "compared": [],
              "sheets": []}
    if replay_of is not None:
        record["replay_of"] = replay_of

    tiles = [{"name": e["name"],
              "png": (run_dir / e["file"]) if e["file"] else None,
              "error": e["error"], "warnings": e["warnings"]}
             for e in record["captured"]]
    record["sheets"] = [p.name for p in sheet.build(tiles, run_dir)]

    if replay_of is not None:
        record["compared"] = _do_replay(record, run_dir, model, previous_dir)
    elif compare_root is not None:
        record["compared"] = _do_compare(record, run_dir, model, compare_root)

    manifest.write(run_dir, record)
    _report(record)

    failed = any(e["error"] for e in record["captured"])
    failed = failed or any(c["verdict"] in {"fail", "new"}
                           for c in record["compared"])
    return 1 if failed else 0


# A single self-contained page is the common case and it used to be the one the
# CLI would not take: without a states.json it exited 2, so every session that
# had one file to capture wrote its own Playwright script instead. This is the
# smallest declaration that is still a declaration - top, middle, foot, and one
# phone width - and it is written to disk rather than held in memory, because
# the point of the state model is that the next run can be edited into shape.
DEFAULT_STATES = [
    {"name": "top", "scroll": 0.0},
    {"name": "middle", "scroll": 0.5},
    {"name": "foot", "scroll": 1.0},
    {"name": "top-phone", "scroll": 0.0, "viewport": [390, 844]},
]


def default_states(page, out_root):
    """Write a starting declaration for `page` and return its path. An existing
    file is never overwritten: once it is edited, it is the declaration."""
    page_path = pathlib.Path(page).resolve()
    if not page_path.exists():
        raise OSError("no such file")
    out_root.mkdir(parents=True, exist_ok=True)
    target = out_root / f"{page_path.stem}.states.json"
    if target.exists():
        return target
    target.write_text(json.dumps({
        "page": str(page_path),
        "defaults": {
            "viewport": [1440, 900],
            "dpr": 2,
            "wait": ["fonts", "networkidle"],
            "settle": {"timeout": 9000, "quiet_frames": 3},
            "compare": {"threshold": 0.2, "max_diff_ratio": 0.002},
        },
        "states": DEFAULT_STATES,
    }, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Capture a page at declared states, measure it, compare it.")
    parser.add_argument("--states", help="path to states.json")
    parser.add_argument("--page",
                        help="an HTML file to capture with a default declaration. "
                             "Writes the states.json it used next to the run so "
                             "the second capture starts from a file you can edit")
    parser.add_argument("--replay", help="path to a manifest.json to re-run")
    parser.add_argument("--out", default="runs", help="where runs are written")
    parser.add_argument("--parallel", type=int, default=1,
                        help="contexts at once. Off by default on purpose: a "
                             "page that adapts to its own frame rate renders "
                             "differently under load")
    parser.add_argument("--compare", action="store_true",
                        help="compare against baseline/<platform>/")
    parser.add_argument("--baseline", default="baseline",
                        help="baseline root")
    args = parser.parse_args(argv)

    given = [bool(args.states), bool(args.replay), bool(args.page)]
    if sum(given) != 1:
        parser.error("give exactly one of --states, --page or --replay")

    if args.page:
        try:
            args.states = str(default_states(args.page, pathlib.Path(args.out)))
        except OSError as exc:
            print(f"{args.page}: {exc}", file=sys.stderr)
            return 2

    if args.replay:
        try:
            previous = manifest.read(args.replay)
        except manifest.ManifestError as exc:
            print(exc, file=sys.stderr)
            return 2
        previous_dir = pathlib.Path(args.replay).resolve().parent
        # manifest.read only checks schema; a hand-edited record may lack the
        # keys --replay needs. That is exit 2: the input did not validate.
        try:
            states_path = previous["inputs"]["states"]["path"]
            parallel = previous["environment"].get("parallel", 1)
            replay_of = {"run_id": previous["run_id"],
                         "captured": previous["captured"]}
        except KeyError as exc:
            print(f"{args.replay}: missing key {exc.args[0]!r}",
                  file=sys.stderr)
            return 2
        out_root = previous_dir.parent
        compare_root = None
    else:
        states_path = args.states
        parallel = args.parallel
        out_root = pathlib.Path(args.out)
        compare_root = args.baseline if args.compare else None
        previous_dir = None
        replay_of = None

    try:
        model = state_model.load(states_path)
    except state_model.StateError as exc:
        print(exc, file=sys.stderr)
        return 2

    # The salt carries a nanosecond clock as well as the declaration path. Two
    # runs of the same states.json inside one second would otherwise land in
    # the same directory, and a replay would overwrite the run it is comparing
    # itself against.
    run_dir = pathlib.Path(out_root) / manifest.new_run_id(
        salt=f"{model['states_path']}:{time.monotonic_ns()}")
    return _execute(model, run_dir, parallel, compare_root,
                    replay_of=replay_of, previous_dir=previous_dir)


if __name__ == "__main__":
    sys.exit(main())
