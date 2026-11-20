#!/usr/bin/env python3
"""Remove a row's material once the row ends (docs/specs/work-placement.md).

A piece of work is one TODO row. Its material is everything a record ties to
it: each lane whose open record names the row (`row_id`) with that lane's
worktree, branch, Claude Code project directory and temporary tree, round
directories, controller state, lock, review record and answer files,
PR journal, lane-run index and the herdr-ops runs it lists,
remote branch and open PR, and the Supervisor's work records for them; and the
investigation whose `status.json` names the row as `idea_row`, with its
branch `investigate/NAME` and worktree with that worktree's Claude Code
project directory when it was never adopted (docs/specs/branch-lanes.md item
7), its untracked Spec, its bare checks' Claude Code project directories and
temporary trees (listed in its `bare-clones.txt`) and its herdr-ops run.

When a row's status becomes `done` or `dropped` and the main checkout holds
that ending state record, the process that put it there removes all of it:
`scripts/todo_v3.py` when it writes the record in the main checkout, and
`harness/farm/integrate.py` `follow_remote` for every ending record that
reached local main since the commit it last brought local main to, by its own
fast-forward or by any other (docs/specs/row-end.md item 3). Before anything is removed, every
process still working for the row is stopped: the herdr workers of the
lanes' runs and of the investigation (`cleanup.py --discard-unfinished`), the
controller's driver of each lane (the holder of `<lane>.lock` other than this
process and its ancestors) with its `round.py`, and a bare check still
running. A lane of the row still open is then closed with
`close_lane.py --row-ended`.

Nothing is removed while a process still uses it (one `lsof` listing taken
after the stops): what is kept is reported with its reason and the command
that removes it, and written to `_dev/farm/controller/leftover/<row>.json`,
which each controller pass retries until nothing is left. What is already
gone is skipped silently, so a second run over the same row reports nothing.
Material no record ties to a row is never touched, and rows that ended before
this existed are never traced back: only an ending this process sees is
handled.

Usage: row_material.py remove --repo REPO --row ROW [--row ROW ...]
       row_material.py retry --repo REPO
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import records  # noqa: E402

RUNTIME = Path("_dev/farm/controller")
ROUNDS = Path("_dev/farm/rounds")
EXPLORE = Path("_dev/explore")
LEFTOVER = RUNTIME / "leftover"
LANE_INDEX = Path("herdr-ops") / "lane-runs"
HERDR_OPS = ROOT / "harness" / "workers" / "scripts"
BARE_CLONES = "bare-clones.txt"
TERMINAL = ("done", "dropped")
STOP_GRACE_S = 10.0


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"row_material_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(("git", "-C", str(repo), *args), capture_output=True, text=True, env=env)


def _settings(repo: Path):
    import repo_policy
    return repo_policy.settings(repo, required=True)


# --------------------------------------------------------------- which rows


def row_status(main: Path, row: str) -> str | None:
    states = records.row_states(main).get(row)
    return states[-1][1].get("status") if states else None


def ended_between(repo: Path, old: str, new: str) -> list[str]:
    """Rows whose ending state record `old..new` added and that are ended now."""
    if not old or old == new:
        return []
    listed = _git(repo, "diff", "--name-only", "-z", "--diff-filter=A", old, new, "--", records.ROWS)
    if listed.returncode:
        return []
    main = records.main_checkout(repo)
    rows: list[str] = []
    for path in filter(None, listed.stdout.split("\0")):
        shown = _git(repo, "show", f"{new}:{path}")
        try:
            record = json.loads(shown.stdout)
        except ValueError:
            continue
        row = record.get("id")
        if (record.get("status") in TERMINAL and isinstance(row, str) and row not in rows
                and row_status(main, row) in TERMINAL):
            rows.append(row)
    return rows


# --------------------------------------------------------------- processes


def process_table() -> dict[int, tuple[int, str]]:
    done = subprocess.run(["ps", "-axo", "pid=,ppid=,args="], capture_output=True, text=True)
    table = {}
    for line in done.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), parts[2] if len(parts) > 2 else "")
    return table


def ancestors(pid: int, table) -> set[int]:
    seen = set()
    while pid in table and pid not in seen and pid > 1:
        seen.add(pid)
        pid = table[pid][0]
    return seen


def descendants(pid: int, table) -> set[int]:
    found, frontier = set(), {pid}
    while frontier:
        children = {p for p, (parent, _) in table.items() if parent in frontier and p not in found}
        found |= children
        frontier = children
    return found


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop(pids: set[int]) -> list[int]:
    """SIGTERM, then SIGKILL after a grace; the pids still alive."""
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    deadline = time.monotonic() + STOP_GRACE_S
    while time.monotonic() < deadline and any(alive(p) for p in pids):
        time.sleep(0.2)
    for pid in pids:
        if alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    time.sleep(0.2)
    return [p for p in pids if alive(p)]


def file_holders(path: Path) -> set[int]:
    if not path.exists():
        return set()
    done = subprocess.run(["lsof", "-t", "--", str(path)], capture_output=True, text=True)
    return {int(p) for p in done.stdout.split() if p.isdigit()}


def open_files() -> list[tuple[int, str]] | None:
    """(pid, path) of every file and cwd a process holds, or None when lsof cannot say."""
    try:
        done = subprocess.run(["lsof", "-n", "-Fpn"], capture_output=True, text=True,
                              errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode not in (0, 1) or not done.stdout:
        return None
    out, pid = [], 0
    for line in done.stdout.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n/"):
            out.append((pid, line[1:]))
    return out


# --------------------------------------------------------------- the removal


class Removal:
    def __init__(self, repo: Path, row: str):
        self.main = records.main_checkout(Path(repo)).resolve()
        self.row = row
        self.removed: list[str] = []
        self.kept: list[dict] = []
        self.common = records.common_dir(self.main)
        self.table = process_table()
        self.own = ancestors(os.getpid(), self.table) | {os.getpid()}
        self._held = None
        self.supervisor_ids: list[str] = []
        self.command = shlex.join([sys.executable, str(HERE / "row_material.py"), "remove",
                                   "--repo", str(self.main), "--row", row])
        self.retry_command = shlex.join([sys.executable, str(HERE / "row_material.py"), "retry",
                                         "--repo", str(self.main)])

    # what is tied

    def lanes(self) -> list[dict]:
        return [lane for lane in records.lanes(self.main) if lane.get("row_id") == self.row
                and isinstance(lane.get("lane"), str)]

    def investigations(self) -> list[Path]:
        found = []
        explore = self.main / EXPLORE
        if not explore.is_dir():
            return found
        for status in sorted(explore.glob("*/status.json")):
            try:
                if json.loads(status.read_text(encoding="utf-8")).get("idea_row") == self.row:
                    found.append(status.parent)
            except (OSError, ValueError, AttributeError):
                continue
        return found

    def lane_ledgers(self, lane: str) -> list[Path]:
        if self.common is None:
            return []
        index = self.common / LANE_INDEX / f"{lane}.txt"
        if not index.is_file():
            return []
        return [Path(line) for line in dict.fromkeys(index.read_text(encoding="utf-8").splitlines())
                if line.strip()]

    def round_dirs(self, lane: str) -> list[Path]:
        rounds = self.main / ROUNDS
        found = [rounds / lane] if (rounds / lane).exists() else []
        if rounds.is_dir():
            found += sorted((p for p in rounds.glob(f"{lane}-c*")
                             if re.fullmatch(re.escape(lane) + r"-c\d+", p.name)),
                            key=lambda p: int(p.name.rsplit("-c", 1)[1]))
        return found

    # bookkeeping

    def keep(self, path, reason: str):
        self.kept.append(dict(path=str(path), reason=reason))

    def held(self, path: Path) -> int | None:
        """A process other than this one using a file or cwd under path, or 0
        when no listing can be read (anything unreadable keeps)."""
        if self._held is None:
            self._held = open_files()
        if self._held is None:
            return 0
        real = os.path.realpath(path)
        prefix = real.rstrip("/") + "/"
        for pid, name in self._held:
            if pid not in self.own and (name == real or name.startswith(prefix)):
                return pid
        return None

    def remove_path(self, path: Path, label: str = ""):
        if not path.exists() and not path.is_symlink():
            return
        if path.is_dir() and not path.is_symlink():
            pid = self.held(path)
            if pid is not None:
                self.keep(path, "open by a running process" + (f" (pid {pid})" if pid else
                                                               " (cannot list open files)"))
                return
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            self.keep(path, str(exc))
            return
        self.removed.append(label or str(path))

    # stops

    def discard_tabs(self, ledger: Path):
        if not ledger.is_file():
            return
        done = subprocess.run([sys.executable, str(HERDR_OPS / "cleanup.py"), "--created-file",
                               str(ledger), "--discard-unfinished"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        if done.returncode:
            self.keep(ledger, "herdr worker tabs not closed: "
                      + ((done.stdout or done.stderr).strip().splitlines() or [""])[-1][:300])

    def read_worker_ids(self, ledger: Path):
        try:
            entries = json.loads(ledger.read_text(encoding="utf-8")).get("created", [])
        except (OSError, ValueError, AttributeError):
            return
        for entry in entries:
            identity = entry.get("attempt_id") or entry.get("worker_id")
            if identity:
                self.supervisor_ids.append(identity)

    def stop_lane(self, lane: str):
        for ledger in self.lane_ledgers(lane):
            self.read_worker_ids(ledger)
            self.discard_tabs(ledger)
        holders = file_holders(self.main / RUNTIME / f"{lane}.lock") - self.own
        targets = set()
        for pid in holders:
            targets |= {pid} | descendants(pid, self.table)
        # A round.py the driver started in its own session is still its work.
        # A whole path component: lane 200400-1 is no prefix of 200400-10.
        named = [re.compile(re.escape(str(d)) + r"(?![^/\s])") for d in self.round_dirs(lane)]
        for pid, (_, args) in self.table.items():
            if "round.py" in args and any(pattern.search(args) for pattern in named):
                targets |= {pid} | descendants(pid, self.table)
        targets -= self.own
        if targets:
            for pid in stop(targets):
                self.keep(f"pid {pid}", f"working for lane {lane} and did not stop")

    def stop_investigation(self, directory: Path):
        ledger = directory / "herdr" / "ledger.json"
        self.read_worker_ids(ledger)
        self.discard_tabs(ledger)
        name = directory.name
        targets = set()
        for pid, (_, args) in self.table.items():
            words = args.split()
            if ("investigate.py" in args and "bare" in words and "--name" in words
                    and words[words.index("--name") + 1:][:1] == [name]):
                targets |= {pid} | descendants(pid, self.table)
        targets -= self.own
        if targets:
            for pid in stop(targets):
                self.keep(f"pid {pid}", f"bare check of {name} did not stop")

    # lanes

    def close_open(self, entry: dict):
        lane = entry["lane"]
        worktree = Path(os.path.expanduser(entry.get("worktree", "")))
        if worktree.is_dir():
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, f"lane {lane} left open: its worktree is open by a running process"
                          + (f" (pid {pid})" if pid else " (cannot list open files)"))
                return False
        # What the close itself takes away, so the report names it too.
        close_lane = _load("close_lane")
        branch = f"lane/{lane}"
        real = Path(os.path.realpath(worktree))
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
        before = [(str(worktree), worktree.exists()),
                  (f"branch {branch}", not _git(self.main, "rev-parse", "--verify", "--quiet",
                                                f"refs/heads/{branch}").returncode),
                  *((str(p), p.exists()) for p in close_lane.claude_project_dirs(config / "projects", real)),
                  (str(close_lane.claude_temp_dir(real)), close_lane.claude_temp_dir(real).exists())]
        argv = [sys.executable, str(HERE / "close_lane.py"), lane, "--repo", str(self.main),
                "--row-ended", "--target", _settings(self.main)["main_branch"]]
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if done.returncode:
            self.keep(worktree, f"lane {lane} not closed: "
                      + ((done.stderr or done.stdout).strip()[-400:]))
            return False
        self.removed.append(f"lane {lane} closed (close record written in {self.main})")
        for line in done.stderr.splitlines():
            if line.startswith("close-lane: abandoning "):
                self.removed.append("commit " + line[len("close-lane: abandoning "):])
        for label, existed in before:
            gone = (_git(self.main, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode
                    if label.startswith("branch ") else not Path(label).exists())
            if existed and gone:
                self.removed.append(label)
        for line in done.stderr.splitlines():
            if "kept" in line:
                self.keep(worktree, line.strip())
        return True

    def lane_material(self, entry: dict, config: dict):
        lane = entry["lane"]
        worktree = Path(os.path.expanduser(entry.get("worktree", "")))
        if worktree.is_dir():
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, "open by a running process" + (f" (pid {pid})" if pid else ""))
                return
            done = _git(self.main, "worktree", "remove", "--force", str(worktree))
            if done.returncode:
                self.keep(worktree, done.stderr.strip())
                return
            self.removed.append(str(worktree))
        branch = f"lane/{lane}"
        if not _git(self.main, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode:
            done = _git(self.main, "branch", "-D", "--", branch)
            if done.returncode:
                self.keep(f"branch {branch}", done.stderr.strip())
            else:
                self.removed.append(f"branch {branch}")
        close_lane = _load("close_lane")
        problem = close_lane.close_claude_project(worktree, self.command)
        if problem:
            self.keep(worktree, problem)
        if config["service"] != "local":
            self.pr_material(lane, config)
        self.lane_runtime(lane)

    def lane_runtime(self, lane: str):
        for directory in self.round_dirs(lane):
            self.remove_path(directory)
        runtime = self.main / RUNTIME
        for path in (runtime / f"{lane}.json", runtime / f"{lane}.lock",
                     runtime / "reviews" / f"{lane}.json", runtime / "reviews" / f"{lane}.lock"):
            self.remove_path(path)
        try:
            items = [i for i in records.input_items(self.main) if i.get("lane") == lane]
        except records.RecordError:
            items = []
        for item in items:
            for suffix in (".txt", ".owner"):
                self.remove_path(runtime / "answers" / f"{item.get('id')}{suffix}")
        if self.common is not None:
            ledgers = self.lane_ledgers(lane)
            for ledger in ledgers:
                self.remove_path(ledger.parent)
            index = self.common / LANE_INDEX / f"{lane}.txt"
            if not any(ledger.parent.exists() for ledger in ledgers):
                self.remove_path(index)
            if not self.kept:
                self.remove_path(self.common / "agent-harness-pr" / f"{lane}.json")
        self.supervisor_ids.append(f"lane:{lane}")

    def pr_material(self, lane: str, config: dict, *, landed: bool = False):
        branch = f"lane/{lane}"
        if config["service"] == "local":
            try:
                host = _load("integrate").hosting(self.main, config)
                for pr in host.prs(branch):
                    if pr["state"] != "merged" and host.close_pr(pr["number"]):
                        self.removed.append(f"PR #{pr['number']} closed without merging")
            except (ValueError, OSError, SystemExit) as exc:
                self.keep(branch, f"local PR not closed: {exc}")
            return
        listed = _git(self.main, "ls-remote", "--exit-code", config["remote"], f"refs/heads/{branch}")
        if listed.returncode == 2 or (not listed.returncode and not listed.stdout.strip()):
            return  # gone from the remote
        if listed.returncode:
            self.keep(f"{config['remote']} {branch}", f"remote not readable: {listed.stderr.strip()[:300]}")
            return
        lease = []
        if landed:
            tip = listed.stdout.split()[0]
            target = f"refs/heads/{config['main_branch']}"
            if _git(self.main, "merge-base", "--is-ancestor", tip, target).returncode:
                self.keep(f"{config['remote']} {branch}", "tip is outside local main")
                return
            lease = [f"--force-with-lease=refs/heads/{branch}:{tip}"]
        # The configured service's open PRs from the lane's branch, closed
        # without merging (declined on Bitbucket).
        try:
            host = _load("integrate").hosting(self.main, config)
            numbers = [pr["number"] for pr in host.open_prs(branch)]
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            self.keep(f"{config['remote']} {branch}", f"open PRs not readable: {str(exc).strip()[:300]}")
            return
        for number in numbers:
            try:
                host.close_pr(number)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                self.keep(f"PR #{number}", f"not closed: {str(exc).strip()[:300]}")
                return
            self.removed.append(f"PR #{number} closed without merging")
        pushed = _git(self.main, "push", "--quiet", *lease, config["remote"], "--delete", branch)
        if pushed.returncode:
            self.keep(f"{config['remote']} {branch}", f"not deleted: {pushed.stderr.strip()[:300]}")
        else:
            self.removed.append(f"remote branch {config['remote']}/{branch}")

    # investigations

    def investigation_material(self, directory: Path, lanes=()):
        close_lane = _load("close_lane")
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
        clones = directory / BARE_CLONES
        if clones.is_file():
            for line in dict.fromkeys(clones.read_text(encoding="utf-8").splitlines()):
                if not line.strip():
                    continue
                clone = Path(line.strip())
                self.remove_path(config / "projects" / close_lane.claude_project_name(clone))
                self.remove_path(close_lane.claude_temp_dir(clone))
        try:
            status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
            spec = status.get("spec")
        except (OSError, ValueError, AttributeError):
            status, spec = {}, None
        # An investigation never adopted keeps its own branch and worktree
        # (docs/specs/branch-lanes.md item 7); an adopted one's became its
        # lane's, which the lane's open record names, removed with the lane's
        # material (item 4).
        if isinstance(status, dict) and isinstance(status.get("worktree"), str):
            worktree = Path(os.path.expanduser(status["worktree"]))
            adopted = any(os.path.realpath(os.path.expanduser(entry.get("worktree") or ""))
                          == os.path.realpath(worktree) for entry in lanes if entry.get("worktree"))
            if not adopted and not self.investigation_worktree(worktree, status.get("branch")):
                return
        if isinstance(spec, str) and spec.startswith("docs/specs/"):
            path = self.main / spec
            if path.is_file() and _git(self.main, "ls-files", "--error-unmatch", "--", spec).returncode:
                self.remove_path(path)
        self.remove_path(directory)

    def investigation_worktree(self, worktree: Path, branch) -> bool:
        """Remove an investigation's worktree, its Claude Code project
        directory and its branch; False when the worktree is kept."""
        if worktree.is_dir():
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, "open by a running process" + (f" (pid {pid})" if pid else ""))
                return False
            done = _git(self.main, "worktree", "remove", "--force", str(worktree))
            if done.returncode:
                self.keep(worktree, done.stderr.strip())
                return False
            self.removed.append(str(worktree))
            problem = _load("close_lane").close_claude_project(worktree, self.command)
            if problem:
                self.keep(worktree, problem)
        if isinstance(branch, str) and branch.startswith("investigate/") and not _git(
                self.main, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode:
            done = _git(self.main, "branch", "-D", "--", branch)
            if done.returncode:
                self.keep(f"branch {branch}", done.stderr.strip())
            else:
                self.removed.append(f"branch {branch}")
        return True

    # the whole row

    def run(self, shared_lanes=()):
        lanes = self.lanes()
        # The shared after-merge close owns the material it keeps for a retry.
        active = [entry for entry in lanes if entry["lane"] not in shared_lanes]
        config = _settings(self.main) if active else {}
        if any(entry.get("closed_at") for entry in active):
            integrate = _load("integrate")
            if config["service"] == "local":
                host = integrate.hosting(self.main, config)
                active = [entry for entry in active if not entry.get("closed_at") or not any(
                    pr["state"] == "merged" for pr in host.prs(f"lane/{entry['lane']}"))]
            else:
                pending = set(integrate.pending_landed_lanes(
                    self.main, config, config["main_branch"],
                    (entry["lane"] for entry in active if entry.get("closed_at"))))
                active = [entry for entry in active if entry["lane"] not in pending]
        investigations = self.investigations()
        for entry in active:
            self.stop_lane(entry["lane"])
        for directory in investigations:
            self.stop_investigation(directory)
        closed = set()
        for entry in active:
            if config["service"] == "local":
                self.pr_material(entry["lane"], config)
            if entry.get("closed_at") or self.close_open(entry):
                closed.add(entry["lane"])
        for entry in active:
            if entry["lane"] in closed:
                self.lane_material(entry, config)
        for directory in investigations:
            self.investigation_material(directory, lanes)
        if self.removed and self.supervisor_ids:
            self.drop_supervisor_work()
        self.settle()
        return self

    def drop_supervisor_work(self):
        try:
            sys.path.insert(0, str(ROOT))
            from harness.supervisor.supervisor import submit
            submit(dict(op="drop_work", ids=list(dict.fromkeys(self.supervisor_ids))))
        except Exception as exc:  # The registry is a view; the material is gone either way.
            print(f"row-material: {self.row}: Supervisor work records not dropped: {exc}", file=sys.stderr)

    def settle(self, *, completed_lane=None):
        from todo_v3 import atomic_write

        leftover = self.main / LEFTOVER / f"{self.row}.json"
        try:
            previous = json.loads(leftover.read_text(encoding="utf-8"))["kept"]
        except FileNotFoundError:
            previous = []
        # A row can have both retryable landed lanes and other held material.
        kept = [item for item in previous if item.get("completed_lane") != completed_lane]
        kept.extend({**item, "completed_lane": completed_lane} if completed_lane else item
                    for item in self.kept)
        if kept:
            command = self.retry_command if any("completed_lane" in item for item in kept) else self.command
            atomic_write(leftover, json.dumps(dict(row=self.row, kept=kept, command=command),
                                              indent=2, ensure_ascii=False) + "\n")
        else:
            leftover.unlink(missing_ok=True)

    def report(self, stream=sys.stderr):
        for item in self.removed:
            print(f"row-material: {self.row}: removed {item}", file=stream)
        for item in self.kept:
            print(f"row-material: {self.row}: kept {item['path']} ({item['reason']}); "
                  f"remove it with: {self.command}", file=stream)


def remove_rows(repo: Path, rows, *, shared_lanes=()) -> list[Removal]:
    """Remove the material of each ended row and report it; never raises."""
    done = []
    for row in dict.fromkeys(rows):
        try:
            removal = Removal(repo, row).run(shared_lanes)
        except Exception as exc:
            print(f"row-material: {row}: removal stopped: {exc}", file=sys.stderr)
            continue
        removal.report()
        done.append(removal)
    return done


def remove_completed_lanes(repo: Path, lanes, close, *, hosted: bool) -> list[str]:
    """Stop landed lanes, then run the shared close and remove their runtime."""
    if not lanes:
        return []
    entries = {entry["lane"]: entry for entry in records.lanes(repo) if entry.get("closed_at")}
    problems = []
    for lane in lanes:
        entry = entries.get(lane)
        if entry is None:
            problems.extend(close(repo, [lane]))
            continue
        removal = remove_completed_lane(repo, entry, close, hosted=hosted)
        problems.extend(f"{item['path']}: {item['reason']}" for item in removal.kept)
    return problems


def remove_completed_lane(repo: Path, entry, close, *, hosted: bool) -> Removal:
    lane = entry["lane"]
    removal = Removal(repo, entry.get("row_id") or lane)
    removal.command = removal.retry_command
    removal.stop_lane(lane)
    worktree = Path(os.path.expanduser(entry['worktree']))
    if worktree.is_dir() and (pid := removal.held(worktree)) is not None:
        reason = f"open by a running process (pid {pid})" if pid else "cannot list open files"
        removal.keep(worktree, reason)
    if not removal.kept:
        for failure in close(repo, [lane]):
            removal.keep(lane, failure)
        if not removal.kept:
            branch = f"refs/heads/lane/{lane}"
            if worktree.exists() or not _git(repo, "show-ref", "--verify", "--quiet", branch).returncode:
                removal.keep(lane, "after-merge close kept the worktree or branch")
            else:
                if hosted:
                    removal.pr_material(lane, _settings(repo), landed=True)
                removal.lane_runtime(lane)
                removal.drop_supervisor_work()
    removal.settle(completed_lane=lane)
    removal.report()
    return removal


def retry(repo: Path) -> list[Removal]:
    """Try landed lane cleanup and retry row cleanup for rows still ended."""
    main = records.main_checkout(Path(repo))
    rows = []
    completed = set()
    for path in sorted((main / LEFTOVER).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            row = record.get("row")
        except (OSError, ValueError, AttributeError):
            continue
        kept = record["kept"]
        completed.update(item["completed_lane"] for item in kept if "completed_lane" in item)
        if (any("completed_lane" not in item for item in kept)
                and isinstance(row, str) and row_status(main, row) in TERMINAL):
            rows.append(row)
    done = []
    if completed:
        integrate = _load("integrate")
        hosted = _settings(main)["service"] != "local"
        for entry in records.lanes(main):
            if entry.get("closed_at") and entry["lane"] in completed:
                done.append(remove_completed_lane(main, entry, integrate.remove_closed, hosted=hosted))
    return done + remove_rows(main, rows, shared_lanes=completed)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    remove = sub.add_parser("remove", help="remove the material of ended rows")
    remove.add_argument("--repo", default=".")
    remove.add_argument("--row", action="append", required=True)
    again = sub.add_parser("retry", help="retry the material kept by earlier removals")
    again.add_argument("--repo", default=".")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if args.command == "remove":
        main_tree = records.main_checkout(repo)
        live = [r for r in args.row if row_status(main_tree, r) not in TERMINAL]
        if live:
            print("row-material: not ended, nothing removed: " + ", ".join(live), file=sys.stderr)
            return 2
        done = remove_rows(repo, args.row)
    else:
        done = retry(repo)
    return 1 if any(r.kept for r in done) else 0


if __name__ == "__main__":
    raise SystemExit(main())
