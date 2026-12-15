#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser

HEADING = "Fullauto"
ROOT_FOLDER = Path("docs/fullauto")
FIELDS = ("folder", "target", "direction", "reward", "reward_reads", "holdout", "holdout_reads",
          "irreversible", "owner_words")
OWNER_FIELDS = FIELDS[1:]
FILL = "(to be filled)"
NONE = "none"
DIRECTIONS = ("higher", "lower")
STATUSES = ("kept", "failed", "closed", "cut")
FAILING = ("failed", "cut")
RETRIES = 2
BARE_LIMIT = 5
FIELD = re.compile(r"- ([^\s:]+): ?")
HASHED = re.compile(r"(\S+) sha256:([0-9a-f]{64})")
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
WHAT = {
    "folder": "the folder under docs/fullauto/ that holds the loop's record, named after the investigation fullauto "
              "started in (written for you)",
    "target": "the target value of the metric, a number",
    "direction": "which way is better: `higher` or `lower`",
    "reward": "the reward command: it imports none of the lane's code and scores, in a process of its own, the "
              "files the lane's code wrote, and prints the metric's value as the last number of its output",
    "reward_reads": "the paths the reward command reads, one for each line after the field, each as "
                    "`PATH sha256:HASH` (`fullauto.py hash PATH` prints the entry; a path is relative to the top "
                    "of the repository, a directory is hashed as a tree)",
    "holdout": "the hold-out command, which the lane's loop never runs, or `none` when none is needed",
    "holdout_reads": "the paths the hold-out command reads, in the form of `reward_reads`, or `none`",
    "irreversible": "the kinds of act that cannot be undone that fullauto may do, and a limit for each, one for "
                    "each line after the field as `KIND: LIMIT`, or `none` when it does none",
    "owner_words": "the owner's words for each item above, as given, one for each line after the field as "
                   "`ITEM: WORDS`",
}


SCRIPT = Path(__file__).resolve()
FULLAUTO_WORKER = (
    "\nThis lane is a round of a fullauto (docs/specs/score-loop.md), a loop toward the target of `## Fullauto` that "
    "runs with no person. Run the candidates of the Spec's Scope, and none of your own: you propose none, and the "
    "lane ends when none is left open. Change the code again and again against the reward command; the command, "
    "the hold-out command and every path `## Fullauto` lists are not yours to change, no code of yours may "
    "change at run time what they do or read, and none reads a path `holdout_reads` names. Run experiments in the background, side by side; commit an "
    "experiment's code and then run `python3 " + str(SCRIPT) + " --root . measure --candidate NAME`, which runs the "
    "reward command and writes the record of the experiment as it ends; an experiment run in a worktree of its own, "
    "beside this one, gives `--root` that worktree and `--into` this one, so that its record lands here. "
    "`status` shows the record's best and latest values and the closed candidates, and `note --text TEXT` keeps a "
    "note for the later rounds beside the record. Cut off an experiment when you judge that "
    "you should, with `python3 " + str(SCRIPT) + " --root . cut --candidate NAME --why TEXT`. A candidate that fails twice to run or to "
    "improve the reward is closed with its result and is not tried again without a materially new reason "
    "(`measure --new-reason TEXT`). Do the acts that cannot be undone that `## Fullauto` names, within the limit it "
    "gives each, and none beyond. The target counts as met only when the reward command, run on the commit as it "
    "stands, prints a value at or past it. When no candidate is left open, end your turn.\n")


class Refused(ValueError):
    pass


def form_text(name: str, folder: str | None = None) -> str:
    lines = [f"`## Fullauto` lies between `## Narrow path` (or `## Preconditions`) and `## Constraints`. It holds "
             "these fields, each a line beginning `- `, the field's name and `: `, going on over indented lines "
             "after it, in this order; fullauto starts only when the owner has filled every one:"]
    for field in FIELDS:
        lines.append(f"- {field}: {WHAT[field]}")
    lines.append("")
    lines.append("The section as it is written into the Spec before the owner fills it:")
    lines.append("")
    lines.append(template(folder or name))
    return "\n".join(lines)


def template(folder: str) -> str:
    return "## Fullauto\n\n" + "".join(
        f"- {field}: {folder if field == 'folder' else FILL}\n" for field in FIELDS)


def read_section(text: str) -> tuple[dict | None, list[str]]:
    import todo_v3
    headings = todo_v3.heading_lines(text)
    start = next((n for n, line in headings if line == f"## {HEADING}"), None)
    if start is None:
        return None, []
    lines = text.splitlines()
    end = next((n for n, line in headings if n > start and line.startswith("## ")), len(lines) + 1)
    held, breaks, fields = lines[start:end - 1], [], {}
    current = None
    for index, line in enumerate(held):
        number = start + 1 + index
        if not line.strip():
            continue
        field = FIELD.match(line)
        if field:
            name = field.group(1)
            if name not in FIELDS:
                breaks.append(f"`{name}` is not a field of ## {HEADING} (line {number})")
                current = None
                continue
            if name in fields:
                breaks.append(f"the field `{name}` is repeated in ## {HEADING} (line {number})")
                current = None
                continue
            fields[name] = [line[field.end():].strip()]
            current = name
        elif current is not None and line[:1] in (" ", "\t"):
            fields[current].append(line.strip())
        else:
            breaks.append(f"`{line}` belongs to no field of ## {HEADING} (line {number})")
    order = [name for name in fields]
    wanted = [name for name in FIELDS if name in fields]
    if order != wanted:
        breaks.append(f"the fields of ## {HEADING} are out of order: {', '.join(f'`{name}`' for name in order)}")
    for name in FIELDS:
        if name not in fields:
            breaks.append(f"the field `{name}` is missing from ## {HEADING}")
    return fields, breaks


def value_of(fields: dict, name: str) -> list[str]:
    return [line for line in fields.get(name, []) if line]


def unfilled(fields: dict) -> list[str]:
    return [name for name in OWNER_FIELDS
            if not value_of(fields, name) or any(FILL in line for line in fields.get(name, []))]


def reads_of(fields: dict, name: str) -> list[tuple[str, str]]:
    found = []
    for line in value_of(fields, name):
        if line.lower() == NONE:
            continue
        matched = HASHED.fullmatch(line)
        found.append((matched.group(1), matched.group(2)) if matched else (line, ""))
    return found


def safe_path(path: str) -> bool:
    parts = Path(path).parts
    return bool(parts) and not Path(path).is_absolute() and ".." not in parts and not path.startswith("~")


def form_breaks(text: str, *, required: bool) -> list[str]:
    fields, breaks = read_section(text)
    if fields is None:
        return []
    if breaks:
        return breaks
    bad = []
    if required:
        empty = unfilled(fields)
        if empty:
            return [f"the items of ## {HEADING} are not all filled, so fullauto does not start: "
                    + ", ".join(f"`{name}`" for name in empty)]
    direction = " ".join(value_of(fields, "direction"))
    if direction and FILL not in direction and direction not in DIRECTIONS:
        bad.append(f"`direction` of ## {HEADING} is `higher` or `lower`, and holds `{direction}`")
    target = " ".join(value_of(fields, "target"))
    if target and FILL not in target and not NUMBER.fullmatch(target):
        bad.append(f"`target` of ## {HEADING} is one number, and holds `{target}`")
    for name in ("reward_reads", "holdout_reads"):
        for line in value_of(fields, name):
            if FILL in line or line.lower() == NONE:
                continue
            matched = HASHED.fullmatch(line)
            if not matched:
                bad.append(f"`{line}` in `{name}` of ## {HEADING} is not `PATH sha256:HASH`")
            elif not safe_path(matched.group(1)):
                bad.append(f"`{line}` in `{name}` of ## {HEADING} names a path that is not under the repository")
    holdout = " ".join(value_of(fields, "holdout")).lower()
    holdout_reads = [line.lower() for line in value_of(fields, "holdout_reads")]
    if holdout == NONE and holdout_reads not in ([NONE], []) and not any(FILL in l for l in holdout_reads):
        bad.append(f"`holdout` of ## {HEADING} is `none` while `holdout_reads` names paths")
    if holdout and holdout != NONE and FILL not in holdout and holdout_reads == [NONE]:
        bad.append(f"`holdout` of ## {HEADING} is a command while `holdout_reads` is `none`")
    return bad


def spec_fields(text: str) -> dict | None:
    fields, _ = read_section(text)
    return fields


def target_of(fields: dict) -> tuple[float, str]:
    return float(" ".join(value_of(fields, "target"))), " ".join(value_of(fields, "direction"))


def command_script(command: str) -> str | None:
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]
    if not words:
        return None
    if "/" in words[0]:
        script = words[0]
    else:
        script = None
        for word in words[1:]:
            if word in ("-m", "-c"):
                break
            if not word.startswith("-"):
                script = word
                break
    if script is None:
        return None
    script = script.removeprefix("./")
    return script if safe_path(script) else None


def forbidden_paths(text: str) -> list[str]:
    fields, _ = read_section(text)
    if fields is None or unfilled(fields):
        return []
    found = []
    for command, reads in (("reward", "reward_reads"), ("holdout", "holdout_reads")):
        script = command_script(" ".join(value_of(fields, command)))
        paths = ([script] if script else []) + [path for path, _ in reads_of(fields, reads)]
        for path in paths:
            if safe_path(path):
                for each in (path.rstrip("/"), path.rstrip("/") + "/**"):
                    if each not in found:
                        found.append(each)
    return found


def met(value: float, target: float, direction: str) -> bool:
    return value >= target if direction == "higher" else value <= target


def better(value: float, than: float, direction: str) -> bool:
    return value > than if direction == "higher" else value < than


def digest_path(root: Path, path: str) -> str | None:
    target = (root / path)
    if target.is_symlink() or not target.exists():
        return None
    if target.is_file():
        return hashlib.sha256(target.read_bytes()).hexdigest()
    found = hashlib.sha256()
    for each in sorted(p for p in target.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        found.update(each.relative_to(target).as_posix().encode() + b"\0" + each.read_bytes() + b"\0")
    return found.hexdigest()


def drifted(root: Path, fields: dict) -> list[str]:
    found = []
    for name in ("reward_reads", "holdout_reads"):
        for path, recorded in reads_of(fields, name):
            now = digest_path(root, path)
            if now is None:
                found.append(f"{path} (`{name}`) is not there")
            elif now != recorded:
                found.append(f"{path} (`{name}`) has the hash {now}, and ## {HEADING} records {recorded}")
    return found



def folder_path(root: Path, folder: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", folder):
        raise Refused(f"the folder name {folder!r} is not one path component")
    return root / ROOT_FOLDER / folder


def read_record(path: Path) -> dict:
    record = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition(": ")
        if separator:
            record[key] = value
    record["file"] = path.name
    return record


def records_of(root: Path, folder: str) -> list[dict]:
    directory = folder_path(root, folder) / "records"
    if not directory.is_dir():
        return []
    return [read_record(path) for path in sorted(directory.glob("*.txt"))]


def write_record(root: Path, folder: str, **fields) -> Path:
    directory = folder_path(root, folder) / "records"
    directory.mkdir(parents=True, exist_ok=True)
    taken = [int(m.group(1)) for p in directory.glob("*.txt") if (m := re.match(r"(\d+)-", p.name))]
    number = max(taken, default=0) + 1
    slug = re.sub(r"[^A-Za-z0-9]+", "-", fields["candidate"]).strip("-").lower()[:40] or "candidate"
    while True:
        path = directory / f"{number:04d}-{slug}.txt"
        try:
            with path.open("x", encoding="utf-8") as stream:
                for key in ("candidate", "commit", "value", "status", "why", "reason"):
                    if fields.get(key) not in (None, ""):
                        stream.write(f"{key}: {' '.join(str(fields[key]).split())}\n")
            return path
        except FileExistsError:
            number += 1


def value_float(record: dict) -> float | None:
    try:
        return float(record["value"])
    except (KeyError, ValueError):
        return None


def latest_value(records: list[dict]) -> float | None:
    for record in reversed(records):
        found = value_float(record)
        if found is not None:
            return found
    return None


def best(records: list[dict], direction: str) -> dict | None:
    chosen = None
    for record in records:
        found = value_float(record)
        if record.get("status") != "kept" or found is None:
            continue
        if chosen is None or better(found, value_float(chosen), direction):
            chosen = record
    return chosen


def failures_of(records: list[dict], candidate: str) -> int:
    count = 0
    for record in records:
        if record.get("candidate") != candidate:
            continue
        if record.get("status") == "closed":
            count = 0
        elif record.get("status") in FAILING:
            count += 1
    return count


def closed(records: list[dict]) -> list[str]:
    return list(dict.fromkeys(r["candidate"] for r in records if r.get("status") == "closed" and "candidate" in r))


def is_closed(records: list[dict], candidate: str) -> bool:
    last = [r for r in records if r.get("candidate") == candidate]
    reopened = False
    for record in last:
        if record.get("status") == "closed":
            reopened = False
        elif record.get("reason"):
            reopened = True
    return any(r.get("status") == "closed" for r in last) and not reopened


def settle_status(records: list[dict], candidate: str, status: str) -> str:
    if status in FAILING and failures_of(records, candidate) + 1 >= RETRIES:
        return "closed"
    return status



def run_command(command: str, cwd: Path) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "AGENT_HARNESS_GIT_GUARD")}
    process = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        output, _ = process.communicate()
    except BaseException:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        raise
    return process.returncode, output


def printed_value(output: str) -> float | None:
    for line in reversed([each for each in output.splitlines() if each.strip()]):
        found = NUMBER.findall(line)
        if found:
            return float(found[-1])
        return None
    return None


def reward_value(root: Path, fields: dict) -> tuple[float | None, str]:
    code, output = run_command(" ".join(value_of(fields, "reward")), root)
    if code:
        return None, f"the reward command exited {code}: {output.strip()[-400:]}"
    value = printed_value(output)
    return value, "" if value is not None else f"the reward command printed no number: {output.strip()[-400:]}"


def head_commit(root: Path) -> str:
    return git(root, "rev-parse", "HEAD").strip()


def git(root: Path, *args: str, check: bool = True) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=env,
                          stdin=subprocess.DEVNULL)
    if check and done.returncode:
        raise Refused(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[-300:]}")
    return done.stdout


def succeeds(root: Path, *args: str) -> bool:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=env,
                          stdin=subprocess.DEVNULL).returncode == 0


def lane_spec(root: Path) -> tuple[str, str]:
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not branch.startswith("lane/"):
        raise Refused(f"{root} is not a lane's worktree: its branch is {branch}")
    relative = f"contracts/{branch[len('lane/'):]}.toml"
    try:
        spec = tomllib.loads((root / relative).read_text(encoding="utf-8"))["spec"]
        opened = git(root, "log", "--diff-filter=A", "--format=%H", "--", relative, check=False).split()
        if opened:
            return git(root, "show", f"{opened[-1]}:{spec}"), spec
        return (root / spec).read_text(encoding="utf-8"), spec
    except (OSError, KeyError, ValueError, Refused) as error:
        raise Refused(f"the Spec of the lane cannot be read through {relative}: {error}") from error


def context(root: Path, spec: Path | None = None) -> tuple[dict, str]:
    text = spec.read_text(encoding="utf-8") if spec else lane_spec(root)[0]
    fields, _ = read_section(text)
    if fields is None:
        raise Refused("the Spec holds no ## Fullauto, so this lane is no fullauto lane")
    empty = unfilled(fields)
    if empty:
        raise Refused(f"the items of ## Fullauto are not all filled: {', '.join(empty)}")
    folder = " ".join(value_of(fields, "folder"))
    return fields, folder


def is_fullauto_lane(root: Path) -> bool:
    try:
        fields, _ = read_section(lane_spec(root)[0])
    except Refused:
        return False
    return fields is not None and not unfilled(fields)



def dirty_code(root: Path) -> str:
    return git(root, "status", "--porcelain", "--", ".", ":(exclude)docs/fullauto", ":(exclude)_dev").strip()


def do_measure(root: Path, args) -> int:
    into = args.into or root
    fields, folder = context(into, args.spec)
    target, direction = target_of(fields)
    records = records_of(into, folder)
    candidate = args.candidate
    if is_closed(records, candidate) and not args.new_reason:
        raise Refused(f"candidate {candidate!r} is closed with its result and is not tried again without a "
                      "materially new reason: give `--new-reason TEXT`")
    if dirty_code(root):
        raise Refused("the worktree holds changes that are not committed, so the value would belong to no commit: "
                      "commit the experiment's code first")
    value, why = reward_value(root, fields)
    commit = head_commit(root)
    ahead = best(records, direction)
    if value is None:
        status, because = "failed", why
    elif ahead is None or better(value, value_float(ahead), direction):
        status, because = "kept", args.why or ""
    else:
        status = "failed"
        because = f"the reward did not improve on the best value {ahead['value']} of commit {ahead['commit'][:12]}"
    status = settle_status(records, candidate, status)
    path = write_record(into, folder, candidate=candidate, commit=commit, value=value, status=status,
                        why=because, reason=args.new_reason)
    print(json.dumps(dict(record=str(path.relative_to(into)), status=status, value=value,
                          target_met=value is not None and met(value, target, direction)), ensure_ascii=False))
    return 0


def do_cut(root: Path, args) -> int:
    into = args.into or root
    fields, folder = context(into, args.spec)
    records = records_of(into, folder)
    status = settle_status(records, args.candidate, "cut")
    path = write_record(into, folder, candidate=args.candidate, commit=head_commit(root), status=status,
                        why=args.why, reason=args.new_reason)
    print(json.dumps(dict(record=str(path.relative_to(into)), status=status), ensure_ascii=False))
    return 0


def do_status(root: Path, args) -> int:
    fields, folder = context(root, args.spec)
    target, direction = target_of(fields)
    records = records_of(root, folder)
    value = latest_value(records)
    chosen = best(records, direction)
    print(json.dumps(dict(folder=folder, target=target, direction=direction, records=len(records),
                          latest=value, goal_open=value is None or not met(value, target, direction),
                          best=chosen and dict(commit=chosen["commit"], value=value_float(chosen)),
                          closed=closed(records)), ensure_ascii=False))
    return 0


def do_hash(root: Path, args) -> int:
    for path in args.paths:
        if not safe_path(path):
            raise Refused(f"{path} is not a path under the repository")
        found = digest_path(root, path)
        if found is None:
            raise Refused(f"{path} is not a file or directory of the repository")
        print(f"{path} sha256:{found}")
    return 0


def do_reward(root: Path, args) -> int:
    fields, _ = context(root, args.spec)
    value, why = reward_value(root, fields)
    if value is None:
        print(why, file=sys.stderr)
        return 1
    print(value)
    return 0


def do_check(root: Path, args) -> int:
    fields, folder = context(root, args.spec)
    target, direction = target_of(fields)
    problems = drifted(root, fields)
    records = records_of(root, folder)
    chosen = best(records, direction)
    if chosen is None:
        problems.append("the record holds no kept experiment, so there is no best value to check")
    else:
        value, why = reward_value(root, fields)
        recorded = value_float(chosen)
        if value is None:
            problems.append(why)
        elif abs(value - recorded) > args.tolerance * max(1.0, abs(recorded)):
            problems.append(f"the reward command prints {value} on {head_commit(root)[:12]}, and the record "
                            f"holds {recorded} for the best commit {chosen['commit'][:12]}")
        else:
            print(f"reward {value} on {head_commit(root)[:12]} matches the record; target {target} "
                  f"({'met' if met(value, target, direction) else 'not met'})")
    for each in problems:
        print(f"FAIL {each}")
    return 1 if problems else 0


EXCLUDED = ("docs/fullauto/", "docs/specs/", "contracts/", "_dev/")


def do_finish(root: Path, args) -> int:
    fields, folder = context(root, args.spec)
    _, direction = target_of(fields)
    chosen = best(records_of(root, folder), direction)
    if chosen is None:
        raise Refused("the record holds no kept experiment")
    commit = chosen["commit"]
    if git(root, "status", "--porcelain", "--", ".", ":(exclude)_dev/").strip():
        raise Refused("the worktree is not clean, so commit its work first")

    import todo_v3
    try:
        main = git(root, "rev-parse", "--verify", todo_v3.selected_main_ref(root) + "^{commit}").strip()
    except todo_v3.V3Error as error:
        raise Refused(f"the selected main cannot be read: {error}") from error

    def changed(old, new):
        return {p for p in git(root, "diff", "--no-renames", "--name-only", old, new).splitlines()
                if not p.startswith(EXCLUDED)}

    base = git(root, "merge-base", "HEAD", main).strip()
    own = (set() if succeeds(root, "merge-base", "--is-ancestor", commit, main)
           else changed(git(root, "merge-base", commit, main).strip(), commit))
    for path in sorted(changed(base, "HEAD") | own):
        source = commit if path in own else base
        if succeeds(root, "cat-file", "-e", f"{source}:{path}"):
            git(root, "checkout", source, "--", path)
        else:
            git(root, "rm", "-q", "-f", "--ignore-unmatch", "--", path)
    if git(root, "status", "--porcelain", "--", ".", ":(exclude)_dev/").strip():
        git(root, "commit", "-q", "-m",
            f"fullauto: the lane ends on the code of {commit[:12]}, the best by the reward ({chosen['value']})")
    print(json.dumps(dict(best=commit, value=value_float(chosen), head=head_commit(root))))
    return 0


def do_note(root: Path, args) -> int:
    fields, folder = context(root, args.spec)
    directory = folder_path(root, folder) / "notes"
    directory.mkdir(parents=True, exist_ok=True)
    number = len(list(directory.glob("*.txt"))) + 1
    path = directory / f"{number:04d}.txt"
    path.write_text(args.text.rstrip("\n") + "\n", encoding="utf-8")
    print(path.relative_to(root))
    return 0


def main(argv=None) -> int:
    parser = OneLineParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--spec", type=Path, default=None)
    subs = parser.add_subparsers(dest="command", required=True)
    p = subs.add_parser("measure")
    p.add_argument("--candidate", required=True)
    p.add_argument("--why", default="")
    p.add_argument("--new-reason", default="")
    p.add_argument("--into", type=Path, default=None)
    p = subs.add_parser("cut")
    p.add_argument("--into", type=Path, default=None)
    p.add_argument("--candidate", required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--new-reason", default="")
    subs.add_parser("status")
    subs.add_parser("reward")
    p = subs.add_parser("check")
    p.add_argument("--tolerance", type=float, default=1e-9)
    subs.add_parser("finish")
    p = subs.add_parser("note")
    p.add_argument("--text", required=True)
    subs.add_parser("hash").add_argument("paths", nargs="+")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        return globals()[f"do_{args.command}"](root, args)
    except Refused as error:
        print(f"ERROR fullauto refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
