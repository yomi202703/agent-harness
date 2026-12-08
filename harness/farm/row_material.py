#!/usr/bin/env python3
"""Remove a row's material once the row ends (docs/specs/work-placement.md).

A piece of work is one TODO row. Its material is everything a record ties to
it: each lane whose open record names the row (`row_id`) with that lane's
worktree, branch, Claude Code project directory and temporary tree, round
directories, the farm's per-lane state, review record and answer files,
PR journal, lane-run index and the herdr-ops runs it lists,
remote branch and open PR, and the Supervisor's work records for them; and the
investigation whose `status.json` names the row as `idea_row`, with the
branch `investigate/NAME` and worktree its adoption made, or that it had from
its start, with that worktree's Claude Code project directory when no lane
took them (docs/specs/branch-lanes.md item 7), its draft or untracked Spec, its bare checks' Claude Code project directories and
temporary trees (listed in its `bare-clones.txt`), their Codex scratch
directories (listed in `bare-codex-scratch.txt`), and its herdr-ops run.

When a row's status becomes `done` or `dropped` the Supervisor's step runs
`row_material.py remove --row ROW` for a drop, and `harness/farm/integrate.py`
`follow_remote` removes the material of every ending record that reached local
main since the commit it last brought local main to, by its own fast-forward or
by any other (docs/specs/farm-rebuild.md item 8). Before anything is removed,
every process still working for the row is stopped: the herdr workers of the
lanes' runs and of the investigation (`cleanup.py --discard-unfinished`), each
step of the row the Supervisor held (`--stop PID:START`, its process group, with
SIGTERM and then SIGKILL after a grace), a `round.py` of each lane, and a bare
check still running. A lane of the row still open is then closed with
`close_lane.py --row-ended`.

Nothing is removed while a process still uses it (one `lsof` listing taken
after the stops): what is kept is reported with its reason and the command
that removes it, and written to `_dev/farm/controller/leftover/<row>.json`;
the exit is 1 and the Supervisor reports it. What is already
gone is skipped silently, so a second run over the same row reports nothing.
Material no record ties to a row is never touched, and rows that ended before
this existed are never traced back: only an ending this process sees is
handled.

An investigation that works in the main checkout has no branch and no
worktree until its adoption (docs/specs/keep-investigate.md item 14). The tab
of a lane's kept agent is closed, and its lane tests removed, before any check
for a process that holds the lane's material; a tab left open is reported and
stops nothing (item 1). `stop-investigation` removes the same investigation
material, and a contract already written for its lane, of an investigation
given up while its idea row stays an idea; `--summary` is then added to that
row (item 12).

`closed-lanes` removes, in one run, what lanes closed earlier left and no
removal above takes (docs/specs/lane-leftovers.md item 2): the round
directories, controller files, answer files, herdr-ops run directories and
lane-run index, PR journal, and Claude Code project directory and temporary
tree of every closed lane whose row is `done` or `dropped` or that has no row.
It removes paths only, and keeps whole a lane that still has a worktree, a
branch or an open PR. `--dry-run --plan FILE` lists what it would remove and
keep, writes FILE and exits 1 when it lists anything kept; without `--dry-run`
it removes only the paths FILE names and writes what it kept to
`_dev/farm/controller/leftover/.closed-lanes.json`. It asks herdr nothing and
runs for the `github` and `local` services only.

Usage: row_material.py remove --repo REPO --row ROW [--row ROW ...] [--stop PID:START ...]
       row_material.py retry --repo REPO
       row_material.py stop-investigation --repo REPO --name NAME [--summary TEXT]
       row_material.py closed-lanes --repo REPO --dry-run --plan FILE
       row_material.py closed-lanes --repo REPO --plan FILE
"""
from __future__ import annotations

import argparse
import bisect
from contextlib import ExitStack, contextmanager
import datetime as dt
import fcntl
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.append(str(ROOT / "harness/workers/scripts"))
sys.path.append(str(HERE))
import investigation_lock  # noqa: E402
from mutation_guard import atomic_write_json  # noqa: E402
import records  # noqa: E402
from one_line_parser import OneLineParser  # noqa: E402

RUNTIME = Path("_dev/farm/controller")
ROUNDS = Path("_dev/farm/rounds")
EXPLORE = Path("_dev/explore")
LEFTOVER = RUNTIME / "leftover"
LANE_INDEX = Path("herdr-ops") / "lane-runs"
HERDR_OPS = ROOT / "harness" / "workers" / "scripts"
BARE_CLONES = "bare-clones.txt"
BARE_CODEX_SCRATCH = "bare-codex-scratch.txt"
TERMINAL = ("done", "dropped")
STOP_GRACE_S = 10.0
WATCHER_GRACE_S = 60.0  # A delivery it is making ends first.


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


def investigation_provider(status):
    """The provider an investigation's agent was started on. A `status.json`
    stored before docs/specs/model-choice.md holds `runtime` and no `provider`;
    its `runtime` is read as its provider."""
    return status.get("provider") or status.get("runtime")


def leaves_review_process(name):
    """The provider table's value for `name`; False for no or an unknown provider."""
    import providers
    entry = providers.PROVIDERS.get(name)
    return bool(entry and entry.leaves_review_process)


class LookupFailed(RuntimeError):
    """A `ps` or `lsof` lookup failed; it is not read as an empty answer."""


def process_table() -> dict[int, tuple[int, str]]:
    done = subprocess.run(["ps", "-axo", "pid=,ppid=,args="], capture_output=True, text=True)
    if done.returncode:
        raise LookupFailed(f"ps -axo listing failed: exit {done.returncode}: {(done.stderr or done.stdout).strip()}")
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


def exited(pid: int) -> bool:
    # A zombie still answers kill(pid, 0) until its parent reaps it. A process
    # that no longer exists gives exit 1 with nothing on standard error.
    state = subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True)
    if state.returncode and state.stderr.strip():
        raise LookupFailed(f"ps -p {pid} failed: exit {state.returncode}: {state.stderr.strip()}")
    return state.stdout.lstrip().startswith("Z") or not alive(pid)


def _precise_start(pid: int) -> str | None:
    sys.path.insert(0, str(ROOT))
    from harness.supervisor.supervisor import precise_start
    return precise_start(pid)


def group_members(group: int) -> list[int]:
    """The processes of a process group that are not zombies."""
    done = subprocess.run(["ps", "-axo", "pid=,pgid=,stat="], capture_output=True, text=True)
    if done.returncode:
        raise LookupFailed(f"ps -axo listing failed: exit {done.returncode}: {(done.stderr or done.stdout).strip()}")
    members = []
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit() and int(parts[1]) == group \
                and not parts[2].startswith("Z"):
            members.append(int(parts[0]))
    return members


def step_group(pid: int, start: str) -> int | None:
    """The process group of a step's launch to stop, or None when it is ended.

    The launch leads its own group. The group is signalled also when the launch
    ended while processes of its group remain, and only while no other process
    holds that id, so the group is not one a newer process given the same id leads."""
    holder = _precise_start(pid)
    if holder is not None and holder != start:
        return None
    return pid if group_members(pid) else None


def stop_groups(groups: set[int]) -> list[int]:
    """SIGTERM, then SIGKILL after a grace, to each group; the groups still holding a process."""
    for group in groups:
        try:
            os.killpg(group, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    deadline = time.monotonic() + STOP_GRACE_S
    while time.monotonic() < deadline and any(group_members(g) for g in groups):
        time.sleep(0.2)
    for group in groups:
        if group_members(group):
            try:
                os.killpg(group, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    time.sleep(0.2)
    return [g for g in groups if group_members(g)]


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


def _lsof(argv: list[str]) -> subprocess.CompletedProcess:
    """One `lsof -w` run (its warnings are not written); exit other than 0 or 1,
    or exit 1 with anything on standard error, is a failed lookup. A file no
    process holds and a process that no longer exists give exit 1 and nothing on
    standard error."""
    done = subprocess.run(["lsof", "-w", *argv], capture_output=True, text=True, errors="replace")
    if done.returncode not in (0, 1) or (done.returncode == 1 and done.stderr.strip()):
        raise LookupFailed(f"lsof {' '.join(argv)} failed: exit {done.returncode}: {done.stderr.strip()}")
    return done


def working_directories(pids) -> dict[int, str]:
    """The working directory of each listed process lsof can see."""
    if not pids:
        return {}
    done = _lsof(["-a", "-d", "cwd", "-p", ",".join(map(str, sorted(pids))), "-Fpn"])
    found, pid = {}, 0
    for line in done.stdout.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n/"):
            found[pid] = line[1:]
    return found


def open_files() -> list[tuple[int, str]] | None:
    """(pid, path) of every file and cwd a process holds, or None when lsof cannot say."""
    try:
        done = subprocess.run(["lsof", "-w", "-n", "-Fpn"], capture_output=True, text=True,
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
    def __init__(self, repo: Path, row: str, steps=()):
        self.main = records.main_checkout(Path(repo)).resolve()
        self.row = row
        self.steps = list(steps)  # (pid, start) of each Supervisor step to stop first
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

    def remove_path(self, path: Path, label: str = "", *, retain: set[Path] | None = None):
        if retain is not None and path in retain:
            return
        if not path.exists() and not path.is_symlink():
            return
        tree = path.is_dir() and not path.is_symlink()
        pid = None
        if tree or retain is not None:
            pid = self.held(path)
            if pid is not None:
                self.keep(path, "open by a running process" + (f" (pid {pid})" if pid else
                                                               " (cannot list open files)"))
        if retain is not None and tree and pid != 0:
            if pid or any(path in retained.parents for retained in retain):
                for child in path.iterdir():
                    self.remove_path(child, retain=retain)
                return
        if pid is not None:
            return
        try:
            if tree:
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            self.keep(path, str(exc))
            return
        self.removed.append(label or str(path))

    # stops

    def discard_tabs(self, ledger: Path) -> subprocess.CompletedProcess[str] | None:
        if not ledger.is_file():
            return None
        self.bind_investigation(ledger)
        done = subprocess.run([sys.executable, str(HERDR_OPS / "cleanup.py"), "--created-file",
                               str(ledger), "--discard-unfinished"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        if done.returncode:
            self.keep(ledger, "herdr worker tabs not closed: "
                      + ((done.stdout or done.stderr).strip().splitlines() or [""])[-1][:300])
        return done

    def bind_investigation(self, ledger: Path):
        """Bind an investigation's own ledger entry to its agent's live session
        first, so an agent resumed in another pane, or after a reboot, is closed
        too (docs/specs/keep-investigate.md item 1)."""
        if ledger.parent.name != "herdr" or ledger.parent.parent.parent != self.main / EXPLORE:
            return
        try:
            status = json.loads((ledger.parent.parent / "status.json").read_text(encoding="utf-8"))
            attempt = status["herdr"]["attempt_id"]
            import investigate
            investigate.bind_session(str(ledger), attempt)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            pass  # The cleanup below reports what it could not close.

    def end_kept(self, lane: str):
        """The lane ends: its test run, its agent's tab and its states go first,
        so no check for a holding process finds them."""
        import kept
        try:
            problem = kept.end(self.main, lane)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            problem = f"the kept agent of lane {lane} was not ended: {exc}"
        if problem:
            print(f"row-material: {self.row}: {problem}", file=sys.stderr)

    def read_worker_ids(self, ledger: Path):
        try:
            entries = json.loads(ledger.read_text(encoding="utf-8")).get("created", [])
        except (OSError, ValueError, AttributeError):
            return
        for entry in entries:
            identity = entry.get("attempt_id") or entry.get("worker_id")
            if identity:
                self.supervisor_ids.append(identity)

    def stop_steps(self):
        """Stop each step of the row the Supervisor held, by its launch's id and start time."""
        groups = {g for pid, start in self.steps if (g := step_group(pid, start)) is not None} - {os.getpgrp()}
        if groups:
            for group in stop_groups(groups):
                self.keep(f"process group {group}", f"working for row {self.row} and did not stop")

    def stop_lane(self, lane: str):
        self.end_kept(lane)
        for ledger in self.lane_ledgers(lane):
            self.read_worker_ids(ledger)
            self.discard_tabs(ledger)
        # A round.py of the lane, wherever it was started.
        # A whole path component: lane 200400-1 is no prefix of 200400-10.
        targets = set()
        named = [re.compile(re.escape(str(d)) + r"(?![^/\s])") for d in self.round_dirs(lane)]
        for pid, (_, args) in self.table.items():
            if "round.py" in args and any(pattern.search(args) for pattern in named):
                targets |= {pid} | descendants(pid, self.table)
        targets -= self.own
        if targets:
            for pid in stop(targets):
                self.keep(f"pid {pid}", f"working for lane {lane} and did not stop")

    def await_watcher(self, directory: Path):
        """Wait for `investigate.py watch`, which ends by itself once the
        investigation is ending and until then holds `watch.lock` open there."""
        try:
            stream = (directory / "watch.lock").open("rb")
        except FileNotFoundError:
            return
        with stream:
            deadline = time.monotonic() + WATCHER_GRACE_S
            while time.monotonic() < deadline:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    time.sleep(0.2)

    def stop_investigation(self, directory: Path, status: dict, table) -> tuple[bool, bool]:
        self.await_watcher(directory)
        name = directory.name
        review_pids = set()
        for pid, (_, args) in table.items():
            words = args.split()
            if ("investigate.py" in args and "bare" in words and "--name" in words
                    and words[words.index("--name") + 1:][:1] == [name]):
                review_pids.add(pid)
        # One agent-harness script serves every repository, so the name also
        # matches another repository's review; its root comes from its directory.
        for pid, cwd in working_directories(review_pids).items():
            if records.main_checkout(Path(cwd).resolve()).resolve() != self.main:
                review_pids.discard(pid)
        targets = review_pids.copy()
        for pid in review_pids:
            targets.update(descendants(pid, table))
        running = targets & self.own
        targets -= self.own
        group = status.get("bare_group")
        leader_exited = False
        if isinstance(group, int) and group > 1:
            # The detached launch owns a group, including children forked
            # after the snapshot. A surviving group can outlive its leader.
            if group in review_pids and not running and group != os.getpgrp() and alive(-group):
                targets.remove(group)
                # Stop each group member through the group target, so a
                # surviving member is counted only once after the stop.
                for pid in targets.copy():
                    try:
                        if os.getpgid(pid) == group:
                            targets.remove(pid)
                    except ProcessLookupError:
                        targets.remove(pid)
                targets.add(-group)
            elif alive(-group) and (group not in table or exited(group)):
                # Without its leader, keep its material while the group still
                # exists. Signal only a group whose leader we can identify.
                leader_exited = True
                running.add(-group)
        if targets:
            running.update(stop(targets))
        for pid in sorted(running):
            label = f"process group {-pid}" if pid < 0 else f"pid {pid}"
            self.keep(label, f"bare check of {name} did not stop")
        # The check runs on the `bare` choice, not the agent's: investigate.py
        # records its provider when it starts. A status stored before that holds
        # `runtime`, which both ran on.
        bare_provider = status.get("bare_provider") or investigation_provider(status)
        orphaned_codex = (leaves_review_process(bare_provider) and isinstance(group, int)
                          and -group in running and (leader_exited or exited(group)))
        if orphaned_codex:
            # Keep the group's scratch and apply holder checks to other material.
            running.remove(-group)
        return bool(running), orphaned_codex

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
            # Main never holds the lane's own commits: the remote branch goes
            # when it stands at the journal's `pr_head`, or main holds that
            # `pr_head` by ancestry (docs/specs/git-hooks.md item 2).
            tip = listed.stdout.split()[0]
            target = f"refs/heads/{config['main_branch']}"
            integrate = _load("integrate")
            try:
                journal = json.loads(integrate.pr_journal(self.main, lane).read_text())
            except (OSError, ValueError):
                journal = {}
            pr_head = journal.get("pr_head", journal.get("head"))
            if not pr_head or (tip != pr_head and _git(
                    self.main, "merge-base", "--is-ancestor", pr_head, target).returncode):
                self.keep(f"{config['remote']} {branch}", "tip is not the landed PR head")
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
        # The remote's `pushurl` is cleared for this one command
        # (docs/specs/git-hooks.md item 4).
        pushed = _git(self.main, "-c", f"remote.{config['remote']}.pushurl=", "push", "--quiet",
                      *lease, config["remote"], "--delete", branch)
        if pushed.returncode:
            self.keep(f"{config['remote']} {branch}", f"not deleted: {pushed.stderr.strip()[:300]}")
        else:
            self.removed.append(f"remote branch {config['remote']}/{branch}")

    # investigations

    @contextmanager
    def lock_investigation(self, directory: Path, *, expected=None):
        with ExitStack() as lock:
            try:
                identity = lock.enter_context(
                    investigation_lock.locked(directory, missing_ok=True, expected=expected))
            except OSError as exc:
                self.keep(directory, str(exc))
                identity = None
            yield identity

    def investigation_material(self, directory: Path, lanes=(), *,
                               tab_cleanup: subprocess.CompletedProcess[str] | None = None,
                               orphaned_codex: bool = False):
        scratch = directory / BARE_CODEX_SCRATCH
        has_scratch_index = scratch.is_file()
        ledger = directory / "herdr" / "ledger.json"
        status_path = directory / "status.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
            # With a draft, a Spec of that name in the checkout is not its own.
            spec = None if status.get("draft") else status.get("spec")
        except (OSError, ValueError, AttributeError):
            status, spec = {}, None
        tab_pending = False
        if tab_cleanup is not None and (has_scratch_index or leaves_review_process(investigation_provider(status))):
            tab_pending = bool(tab_cleanup.returncode)
            if not tab_pending:
                result = json.loads(tab_cleanup.stdout)["result"]
                if result.get("refused_self"):
                    self.keep(ledger, "herdr cleanup cannot close its own tab")
                    tab_pending = True
                elif result.get("predates_reboot"):
                    self.keep(ledger, "herdr cleanup left the pre-reboot tab open")
                    tab_pending = True
        if tab_cleanup is not None and not tab_pending:
            self.read_worker_ids(ledger)
        kept_before = len(self.kept)
        if has_scratch_index:
            paths = list(dict.fromkeys(filter(None, scratch.read_text(encoding="utf-8").splitlines())))
            if orphaned_codex and paths:
                # Reviews register one scratch directory at a time. Only
                # the last registration can belong to the surviving group.
                review_scratch = Path(paths.pop())
                if review_scratch.exists():
                    self.keep(review_scratch, "detached Codex bare check is still running")
            for path in paths:
                self.remove_path(Path(path))
        scratch_kept = orphaned_codex or len(self.kept) > kept_before
        close_lane = _load("close_lane")
        config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
        clones = directory / BARE_CLONES
        kept_before = len(self.kept)
        if clones.is_file():
            for line in dict.fromkeys(clones.read_text(encoding="utf-8").splitlines()):
                if not line.strip():
                    continue
                clone = Path(line.strip())
                self.remove_path(config / "projects" / close_lane.claude_project_name(clone))
                self.remove_path(close_lane.claude_temp_dir(clone))
        clones_kept = len(self.kept) > kept_before
        # Keep the scratch index while tab closure is pending so a retry can
        # follow the same cleanup path even after the scratch itself is gone.
        # A retry can release the scratch and still find local files open.
        # Keep pruning their unused siblings until the whole directory is free.
        partial_cleanup = (scratch_kept or tab_pending
                           or (has_scratch_index and self.held(directory) is not None))
        if partial_cleanup:
            retained = {status_path, scratch, directory / investigation_lock.ENDING}
            if clones_kept:
                retained.add(clones)
            if tab_pending:
                retained.add(ledger)
            self.remove_path(directory, retain=retained)
        # An investigation never adopted keeps its own branch and worktree
        # (docs/specs/branch-lanes.md item 7); an adopted one's became its
        # lane's, which the lane's open record names, removed with the lane's
        # material (item 4).
        if isinstance(status, dict) and isinstance(status.get("worktree"), str):
            worktree = Path(os.path.expanduser(status["worktree"]))
            adopted = any(os.path.realpath(os.path.expanduser(entry.get("worktree") or ""))
                          == os.path.realpath(worktree) for entry in lanes if entry.get("worktree"))
            if not adopted and not self.investigation_worktree(
                    worktree, status.get("branch"), tab_pending=tab_pending):
                return
        if isinstance(spec, str) and spec.startswith("docs/specs/"):
            path = self.main / spec
            if path.is_file() and _git(self.main, "ls-files", "--error-unmatch", "--", spec).returncode:
                self.remove_path(path)
        if not partial_cleanup:
            self.remove_path(directory)

    def investigation_worktree(self, worktree: Path, branch, *, tab_pending: bool) -> bool:
        """Clean up the worktree and branch, pausing investigation cleanup if the holder check fails."""
        pending_reason = "investigation tab closure pending"
        if tab_pending and worktree.is_dir():
            self.keep(worktree, pending_reason)
        elif worktree.is_dir():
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
            if tab_pending:
                self.keep(f"branch {branch}", pending_reason)
                return True
            done = _git(self.main, "branch", "-D", "--", branch)
            if done.returncode:
                self.keep(f"branch {branch}", done.stderr.strip())
            else:
                self.removed.append(f"branch {branch}")
        return True

    # the whole row

    def run(self, shared_lanes=()):
        self.stop_steps()
        with ExitStack() as pins:
            self.remove_material(pins, shared_lanes)
        if self.removed and self.supervisor_ids:
            self.drop_supervisor_work()
        self.settle()
        return self

    def remove_material(self, pins: ExitStack, shared_lanes=()):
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
                # A lane whose PR cannot be read is not yielded, and its
                # removal stays pending (docs/specs/git-hooks.md item 2): it
                # is kept for a retry, not removed as an unlanded lane.
                held = set()
                for lane in [entry["lane"] for entry in active if entry.get("closed_at")]:
                    unread = []
                    if list(integrate.pending_landed_lanes(
                            self.main, config, config["main_branch"], [lane], unread)):
                        held.add(lane)
                    for problem in unread:
                        self.keep(f"lane {lane}", problem)
                        held.add(lane)
                active = [entry for entry in active if entry["lane"] not in held]
        ending = {}
        for directory in self.investigations():
            with self.lock_investigation(directory) as identity:
                if identity is None:
                    continue
                # Read under the lock because another cleanup can remove the
                # status file once we release it to stop the bare check.
                status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
                if status.get("idea_row") != self.row:
                    continue
                (directory / investigation_lock.ENDING).touch()
                # Keep the inode allocated between locks, even if another
                # cleanup unlinks the directory and its name is reused.
                pinned = os.dup(identity)
                pins.callback(os.close, pinned)
                ending[directory] = (pinned, status)
        for entry in active:
            self.stop_lane(entry["lane"])
        stopped = {}
        for directory, (expected, status) in ending.items():
            with self.lock_investigation(directory, expected=expected) as identity:
                if identity is None:
                    continue
                tab_cleanup = self.discard_tabs(directory / "herdr" / "ledger.json")
                # A review may have started after the initial process snapshot.
                # Capture it while the name still identifies this investigation.
                table = process_table()
            bare_running, orphaned_codex = self.stop_investigation(directory, status, table)
            if not bare_running:
                stopped[directory] = (expected, tab_cleanup, orphaned_codex)
        closed = set()
        for entry in active:
            if config["service"] == "local":
                self.pr_material(entry["lane"], config)
            if entry.get("closed_at") or self.close_open(entry):
                closed.add(entry["lane"])
        for entry in active:
            if entry["lane"] in closed:
                self.lane_material(entry, config)
        for directory, (expected, tab_cleanup, orphaned_codex) in stopped.items():
            with self.lock_investigation(directory, expected=expected) as identity:
                if identity is not None:
                    self.investigation_material(directory, lanes, tab_cleanup=tab_cleanup,
                                                orphaned_codex=orphaned_codex)

    def drop_supervisor_work(self):
        try:
            sys.path.insert(0, str(ROOT))
            from harness.supervisor.supervisor import submit
            submit(dict(op="drop_work", ids=list(dict.fromkeys(self.supervisor_ids))))
        except Exception as exc:  # The registry is a view; the material is gone either way.
            print(f"row-material: {self.row}: Supervisor work records not dropped: {exc}", file=sys.stderr)

    def settle(self, *, completed_lane=None):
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
            atomic_write_json(leftover, dict(row=self.row, kept=kept, command=command))
        else:
            leftover.unlink(missing_ok=True)

    def report(self, stream=sys.stderr):
        for item in self.removed:
            print(f"row-material: {self.row}: removed {item}", file=stream)
        for item in self.kept:
            print(f"row-material: {self.row}: kept {item['path']} ({item['reason']}); "
                  f"remove it with: {self.command}", file=stream)


class GivenUp(Removal):
    """The removal of an investigation given up, its idea row kept: its
    material and no lane of the row."""

    def __init__(self, repo: Path, name: str, row: str):
        super().__init__(repo, row)
        self.name = name
        self.command = shlex.join([sys.executable, str(HERE / "row_material.py"), "stop-investigation",
                                   "--repo", str(self.main), "--name", name, "--row", row])
        self.retry_command = self.command

    def lanes(self) -> list[dict]:
        return []

    def investigations(self) -> list[Path]:
        directory = self.main / EXPLORE / self.name
        return [directory] if (directory / "status.json").is_file() else []

    def remove_material(self, pins: ExitStack, shared_lanes=()):
        super().remove_material(pins, shared_lanes)
        self.contracts()

    def contracts(self):
        """A contract already written for the lane that did not open."""
        opened = {lane.get("lane") for lane in records.lanes(self.main)}
        for path in sorted(records.target(self.main, "contracts").glob("*.toml")):
            try:
                contract = tomllib.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            relative = path.relative_to(self.main).as_posix()
            if (contract.get("row_id") == self.row and contract.get("lane") not in opened
                    and _git(self.main, "ls-files", "--error-unmatch", "--", relative).returncode):
                self.remove_path(path)


def stop_investigation(repo: Path, name: str, summary: str | None, row: str | None = None) -> int:
    """Remove the investigation `state stopped` gave up, report it on standard
    output, and add what is to be kept to its idea row."""
    main = records.main_checkout(repo).resolve()
    status_path = main / EXPLORE / name / "status.json"
    # A run again after the removal finds no status.json: its row is the given
    # one, and what is left is the summary.
    if status_path.exists() or not row:
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
            row = status["idea_row"]
        except (OSError, ValueError, KeyError) as exc:
            print(f"row-material: investigation {name} is unavailable: {exc}")
            return 2
        if not status.get("stopping"):
            print(f"row-material: investigation {name} was not given up, nothing removed")
            return 2
    removal = GivenUp(main, name, row).run()
    removal.report(sys.stdout)
    code = 1 if removal.kept else 0
    if summary:
        import todo_v3 as V
        try:
            # The investigation is removed and no longer counts among the row's.
            _, landed = V.add_to_idea(main, row, summary, gone={name})
            if landed is None:
                print(f"row-material: {row}: the idea row already holds the text")
            else:
                print(f"row-material: {row}: added to the idea row: {json.dumps(landed, ensure_ascii=False)}")
                if not landed.get("landed") and V.configured(main):
                    print(f"row-material: {row}: {V.carry_hint(main)}")
        except Exception as exc:  # The words are the owner's: report them rather than lose them.
            print(f"row-material: {row}: not added to the idea row ({exc}); the text was:\n{summary}")
            code = 1
    return code


def remove_rows(repo: Path, rows, *, shared_lanes=(), steps=()) -> list:
    """Remove the material of each ended row and report it. A row whose removal
    raises is reported and returned with its reason kept, so it counts among the
    rows not removed."""
    from types import SimpleNamespace
    done = []
    for row in dict.fromkeys(rows):
        try:
            removal = Removal(repo, row, steps).run(shared_lanes)
        except Exception as exc:
            print(f"row-material: {row}: removal stopped: {exc}", file=sys.stderr)
            kept = [dict(path=row, reason=f"removal stopped: {exc}")]
            # Kept in the row's leftover record, as material kept is, so it is
            # taken up from there (docs/specs/landing-guard.md item 5).
            try:
                stopped = Removal.__new__(Removal)
                stopped.main = records.main_checkout(Path(repo)).resolve()
                stopped.row, stopped.kept = row, kept
                stopped.command = shlex.join([sys.executable, str(HERE / "row_material.py"), "remove",
                                              "--repo", str(stopped.main), "--row", row])
                stopped.retry_command = stopped.command
                stopped.settle()
            except Exception as record_exc:
                print(f"row-material: {row}: its leftover record was not written: {record_exc}", file=sys.stderr)
            done.append(SimpleNamespace(row=row, kept=kept, removed=[]))
            continue
        removal.report()
        done.append(removal)
    return done


def remove_completed_lanes(repo: Path, lanes, close, *, hosted: bool, unrecorded=None) -> list[str]:
    """Stop landed lanes, then run the shared close and remove their runtime.

    The close failures of a lane with no close entry have no leftover record:
    they are also appended to `unrecorded` when it is given
    (docs/specs/landing-guard.md item 5)."""
    if not lanes:
        return []
    entries = {entry["lane"]: entry for entry in records.lanes(repo) if entry.get("closed_at")}
    problems = []
    for lane in lanes:
        entry = entries.get(lane)
        if entry is None:
            failed = close(repo, [lane])
            problems.extend(failed)
            if unrecorded is not None:
                unrecorded.extend(failed)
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


# --------------------------------------------------------------- closed lanes

CLOSED_LANES_RECORD = LEFTOVER / ".closed-lanes.json"
CLOSED_AT_FORM = "%Y-%m-%dT%H:%M:%SZ"
CLOSED_LANES_SERVICES = ("github", "local")


class ClosedLanesError(Exception):
    """A run that stops on an error: exit 1, no FILE and no record written."""


def norm_path(path) -> str:
    """`~` expanded, absolute, the parent resolved and the name kept."""
    absolute = os.path.abspath(os.path.expanduser(str(path)))
    return os.path.join(os.path.realpath(os.path.dirname(absolute)), os.path.basename(absolute))


def _load_file(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def ps_pairs() -> dict[int, tuple[int, str]]:
    """One `ps -axo pid=,ppid=` listing as `ancestors` reads a table; a failed listing stops the run."""
    done = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True)
    if done.returncode:
        raise ClosedLanesError(f"ps -axo listing failed: {(done.stderr or done.stdout).strip()}")
    table = {}
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), "")
    return table


def lsof_listing() -> tuple[list[tuple[int, str]] | None, str]:
    """(pid, path) of every open file and cwd from one `lsof -n -Fpn +w` run, or (None, why).

    Any exit other than 0 or any standard-error output leaves the listing
    unusable: every path is then kept."""
    try:
        done = subprocess.run(["lsof", "-n", "-Fpn", "+w"], capture_output=True, text=True, errors="replace")
    except OSError as exc:
        return None, f"cannot list open files: {exc}"
    if done.returncode or done.stderr:
        return None, f"cannot list open files: lsof exit {done.returncode}: {done.stderr.strip()}"
    out, pid = [], 0
    for line in done.stdout.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n/"):
            out.append((pid, line[1:]))
    return out, ""


class HeldPaths:
    """Which paths a process other than this run and its ancestors holds, from one listing."""

    def __init__(self, listing, own, why: str = ""):
        self.why = why
        self.usable = listing is not None
        self.pids: dict[str, int] = {}
        for pid, name in listing or []:
            if pid not in own:
                self.pids.setdefault(name, pid)
        self.names = sorted(self.pids)

    def holder(self, path) -> str | None:
        """A reason the path is held, or None."""
        if not self.usable:
            return self.why
        real = os.path.realpath(path)
        if real in self.pids:
            return f"open by a running process (pid {self.pids[real]})"
        prefix = real.rstrip("/") + "/"
        at = bisect.bisect_left(self.names, prefix)
        if at < len(self.names) and self.names[at].startswith(prefix):
            return f"open by a running process (pid {self.pids[self.names[at]]})"
        return None


class Lane:
    def __init__(self, name: str):
        self.name = name
        self.rows: list = []
        self.worktrees: list[str] = []
        self.closed_ats: list = []
        self.closed = False
        self.selected = False
        self.unselected_why = ""
        self.whole: list[str] = []
        self.closed_ts: float | None = None
        self.entries: list = []
        self.rundirs: list[tuple[str, object]] = []  # (path, "gone" | Entry | round Entry | reason)


class Entry:
    def __init__(self, path: str, kind: str):
        self.path = path
        self.kind = kind
        self.lanes: list[str] = []
        self.keep: str | None = None
        self.worktree: str | None = None  # a project directory's worktree, resolved


class ClosedLanes:
    def __init__(self, repo, plan, dry_run: bool):
        self.repo = repo
        self.plan = Path(os.path.abspath(os.path.expanduser(str(plan))))
        self.dry_run = dry_run
        self.lanes: dict[str, Lane] = {}
        self.entries: dict[str, Entry] = {}
        self.file_remove: set[str] | None = None

    def prepare(self):
        """Resolve the repository as `Removal` does: its main checkout and Git common directory."""
        self.main = records.main_checkout(Path(self.repo)).resolve()
        self.common = records.common_dir(self.main)
        if self.common is None:
            raise ClosedLanesError(f"{self.main} is not a git repository")
        self.command = shlex.join([sys.executable, str(HERE / "row_material.py"), "closed-lanes",
                                   "--repo", str(self.main), "--dry-run", "--plan", str(self.plan)])
        self.close_lane = _load("close_lane")

    # --- the run

    def run(self) -> int:
        try:
            return self.go()
        except ClosedLanesError as exc:
            print(f"row-material: closed-lanes: stopped: {exc}", file=sys.stderr)
            return 1

    def go(self) -> int:
        if self.dry_run:
            try:
                if self.plan.is_file() or self.plan.is_symlink():
                    self.plan.unlink()
            except OSError as exc:
                raise ClosedLanesError(f"cannot remove the earlier plan {self.plan}: {exc}") from exc
        else:
            self.file_remove = self.read_plan()
        self.prepare()
        self.select()
        handled = self.handled()
        if self.dry_run:
            return self.list_plan(handled)
        return self.remove(handled)

    def read_plan(self) -> set[str]:
        try:
            plan = json.loads(self.plan.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ClosedLanesError(f"plan {self.plan} cannot be read: {exc}") from exc
        form = ClosedLanesError(f"plan {self.plan} does not hold the form --dry-run writes")
        if not isinstance(plan, dict) or not isinstance(plan.get("lanes"), dict) \
                or not isinstance(plan.get("kept_whole"), dict):
            raise form
        paths = set()
        for lane in plan["lanes"].values():
            if (not isinstance(lane, dict) or not isinstance(lane.get("remove"), list)
                    or not isinstance(lane.get("keep"), list)
                    or not all(isinstance(p, str) for p in lane["remove"])
                    or not all(isinstance(k, dict) and isinstance(k.get("path"), str)
                               and isinstance(k.get("reason"), str) for k in lane["keep"])):
                raise form
            paths.update(lane["remove"])
        if not all(isinstance(v, str) for v in plan["kept_whole"].values()):
            raise form
        return paths

    # --- what is selected

    def select(self):
        try:
            settings = _settings(self.main)
        except Exception as exc:
            raise ClosedLanesError(f".agent-harness.json cannot be read: {exc}") from exc
        self.config = settings
        if settings["service"] not in CLOSED_LANES_SERVICES:
            raise ClosedLanesError(f"service {settings['service']!r} is not supported: "
                                   f"only {' and '.join(CLOSED_LANES_SERVICES)}")
        self.own = ancestors(os.getpid(), ps_pairs()) | {os.getpid()}
        self.read_lanes()
        self.read_whole_reasons()
        listing, why = lsof_listing()
        self.holders = HeldPaths(listing, self.own, why)
        self.collect()
        self.judge()

    def read_lanes(self):
        try:
            entries = records.lanes(self.main)
        except (records.RecordError, OSError) as exc:
            raise ClosedLanesError(f"lane records cannot be read: {exc}") from exc
        for entry in entries:
            worktree = entry.get("worktree")
            if not isinstance(worktree, str) or not worktree:
                raise ClosedLanesError(f"lane {entry.get('lane')!r} has no worktree in its record")
        for entry in entries:
            if not isinstance(entry.get("lane"), str):
                continue
            lane = self.lanes.setdefault(entry["lane"], Lane(entry["lane"]))
            for field, value in ((lane.rows, entry.get("row_id") or None), (lane.worktrees, entry["worktree"]),
                                 (lane.closed_ats, entry.get("closed_at") or None)):
                if value not in field:
                    field.append(value)
        statuses: dict[str, str | None] = {}
        for lane in self.lanes.values():
            lane.closed = any(lane.closed_ats)
            for row in lane.rows:
                if row is not None and row not in statuses:
                    try:
                        statuses[row] = row_status(self.main, row)
                    except (records.RecordError, OSError) as exc:
                        raise ClosedLanesError(f"row records cannot be read: {exc}") from exc
            ended = [row is None or statuses[row] in TERMINAL for row in lane.rows]
            lane.selected = lane.closed and all(ended)
            if not lane.closed:
                lane.unselected_why = "open"
            elif not lane.selected:
                lane.unselected_why = "its row is not done or dropped"
            if lane.selected and any(len(v) > 1 for v in (lane.rows, lane.worktrees, lane.closed_ats)):
                lane.whole.append(f"its records differ: row_id {lane.rows}, worktree {lane.worktrees}, "
                                  f"closed_at {lane.closed_ats}")
            elif lane.selected:
                try:
                    lane.closed_ts = dt.datetime.strptime(lane.closed_ats[0], CLOSED_AT_FORM).replace(
                        tzinfo=dt.timezone.utc).timestamp()
                except (ValueError, TypeError) as exc:
                    raise ClosedLanesError(f"lane {lane.name}: closed_at {lane.closed_ats[0]!r} "
                                           f"is not in the form {CLOSED_AT_FORM}") from exc

    def read_whole_reasons(self):
        selected = [lane for lane in self.lanes.values() if lane.selected]
        everyone: list[str] = []
        local = _git(self.main, "for-each-ref", "--format=%(refname)", "refs/heads/lane/")
        branches = set(local.stdout.split())
        if local.returncode:
            everyone.append(f"local branches cannot be read: {local.stderr.strip()[:300]}")
        remote_branches: set[str] = set()
        remote = self.config.get("remote")
        if self.config["service"] == "github":
            listed = _git(self.main, "ls-remote", remote, "refs/heads/lane/*")
            if listed.returncode:
                everyone.append(f"remote {remote} cannot be read: {listed.stderr.strip()[:300]}")
            remote_branches = {line.split()[1] for line in listed.stdout.splitlines() if len(line.split()) > 1}
        self.items: dict[str, list] = {}
        try:
            for item in records.input_items(self.main):
                self.items.setdefault(item.get("lane"), []).append(item)
        except (records.RecordError, OSError) as exc:
            everyone.append(f"human-input items cannot be read: {exc}")
        host = None
        if self.config["service"] == "local":
            try:
                host = _load("integrate").hosting(self.main, self.config)
            except Exception as exc:
                everyone.append(f"local PRs cannot be read: {exc}")
        for lane in selected:
            lane.whole.extend(everyone)
            for worktree in lane.worktrees:
                try:
                    os.lstat(os.path.expanduser(worktree))
                    lane.whole.append(f"worktree {worktree} is on disk")
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    lane.whole.append(f"worktree {worktree} cannot be read: {exc}")
            branch = f"refs/heads/lane/{lane.name}"
            if branch in branches:
                lane.whole.append(f"local branch lane/{lane.name}")
            if branch in remote_branches:
                lane.whole.append(f"remote branch {remote}/lane/{lane.name}")
            if host is not None:
                try:
                    lane.whole.extend(f"open PR #{pr['number']}" for pr in host.open_prs(f"lane/{lane.name}"))
                except Exception as exc:
                    lane.whole.append(f"open PRs cannot be read: {exc}")

    # --- the paths

    def add(self, path, kind: str, lane: Lane, worktree=None):
        path = norm_path(path)
        if not os.path.lexists(path):
            return None
        entry = self.entries.get(path)
        if entry is None:
            entry = self.entries[path] = Entry(path, kind)
            entry.worktree = worktree
        if lane.name not in entry.lanes:
            entry.lanes.append(lane.name)
            lane.entries.append(entry)
        return entry

    def collect(self):
        rounds = self.main / ROUNDS
        names = sorted(os.listdir(rounds)) if rounds.is_dir() else []
        runtime = self.main / RUNTIME
        close_lane = self.close_lane
        projects = close_lane.claude_projects()
        for lane in self.lanes.values():
            for name in names:
                if name == lane.name or re.fullmatch(re.escape(lane.name) + r"-c\d+", name):
                    self.add(rounds / name, "round", lane)
            for path in (runtime / f"{lane.name}.json", runtime / f"{lane.name}.lock",
                         runtime / "reviews" / f"{lane.name}.json", runtime / "reviews" / f"{lane.name}.lock"):
                self.add(path, "controller", lane)
            for worktree in lane.worktrees:
                real = Path(os.path.realpath(os.path.expanduser(worktree)))
                try:
                    candidates = close_lane.claude_project_dirs(projects, real)
                except OSError as exc:
                    entry = self.add(projects, "projects", lane)
                    if entry is not None:
                        entry.keep = f"Claude project directories cannot be listed: {exc}"
                    candidates = []
                for project in candidates:
                    self.add(project, "project", lane, worktree=str(real))
                self.add(close_lane.claude_temp_dir(real), "temp", lane)
        selected = [lane for lane in self.lanes.values() if lane.selected]
        for lane in selected:
            for item in self.items.get(lane.name, []):
                for suffix in (".txt", ".owner"):
                    self.add(runtime / "answers" / f"{item.get('id')}{suffix}", "answer", lane)
        self.collect_runs(selected)
        for lane in selected:
            self.add(self.common / LANE_INDEX / f"{lane.name}.txt", "index", lane)
            self.add(self.common / "agent-harness-pr" / f"{lane.name}.json", "journal", lane)

    def collect_runs(self, selected):
        sys.path.insert(0, str(HERDR_OPS))
        try:
            common = _load_file("row_material__common", HERDR_OPS / "_common.py")
        finally:
            sys.path.remove(str(HERDR_OPS))
        self.runs_root = norm_path(common.runs_root())
        for lane in selected:
            index = self.common / LANE_INDEX / f"{lane.name}.txt"
            if not index.is_file():
                continue
            for line in dict.fromkeys(index.read_text(encoding="utf-8").splitlines()):
                if not line.strip():
                    continue
                run = norm_path(os.path.dirname(os.path.expanduser(line)))
                if not os.path.lexists(run):
                    lane.rundirs.append((run, "gone"))
                    continue
                inside = None
                walk = run
                while True:
                    found = self.entries.get(walk)
                    if found is not None and found.kind == "round":
                        inside = found
                        break
                    if walk == os.path.dirname(walk):
                        break
                    walk = os.path.dirname(walk)
                if inside is not None:
                    lane.rundirs.append((run, inside))
                elif run.startswith(self.runs_root.rstrip("/") + "/"):
                    lane.rundirs.append((run, self.add(run, "rundir", lane)))
                else:
                    entry = self.add(run, "elsewhere", lane)
                    entry.keep = "a run directory outside every round directory and the herdr-ops runs root"
                    lane.rundirs.append((run, entry))

    # --- what is kept

    def judge(self):
        for entry in self.entries.values():
            if entry.keep:
                continue
            entry.keep = self.base_keep(entry)
        for entry in self.entries.values():
            if entry.kind == "temp" and not entry.keep:
                for name in entry.lanes:
                    kept = [p for p in self.lanes[name].entries if p.kind == "project" and p.keep]
                    if kept:
                        entry.keep = f"a project directory of lane {name} is kept: {kept[0].path}"
                        break
        for lane in self.lanes.values():
            if not lane.selected:
                continue
            for entry in lane.entries:
                if entry.kind == "index" and not entry.keep:
                    entry.keep = self.index_keep(lane)
        for lane in self.lanes.values():
            if not lane.selected:
                continue
            for entry in lane.entries:
                if entry.kind == "journal" and not entry.keep:
                    other = [p for p in lane.entries if p.kind != "journal" and p.keep]
                    if other:
                        entry.keep = f"another path of the lane is kept: {other[0].path}"

    def base_keep(self, entry: Entry) -> str | None:
        for name in entry.lanes:
            lane = self.lanes[name]
            if not lane.selected:
                return f"named by lane {name}, which is not handled ({lane.unselected_why})"
            if lane.whole:
                return f"lane {name} is kept whole"
        held = self.holders.holder(entry.path)
        if held:
            return held
        if entry.kind in ("project", "temp") and os.path.islink(entry.path):
            return "a symbolic link"
        if entry.kind == "project":
            problem = self.project_problem(entry)
            if problem:
                return problem
        if self.file_remove is not None and entry.path not in self.file_remove:
            return "not named for removal by the plan"
        return None

    def project_problem(self, entry: Entry) -> str | None:
        project = Path(entry.path)
        projects = self.close_lane.claude_projects()
        if projects.is_symlink() or not project.is_dir():
            return "not an unlinked project directory"
        try:
            problem = self.close_lane.claude_project_problem(project, Path(entry.worktree), projects.parent)
            if problem:
                return problem
            newest = 0.0
            def fail(exc):
                raise exc
            for top, _, files in os.walk(project, onerror=fail):
                for name in files:
                    info = os.lstat(os.path.join(top, name))
                    if stat.S_ISREG(info.st_mode):
                        newest = max(newest, info.st_mtime)
        except (OSError, ValueError, OverflowError) as exc:
            return str(exc)
        for name in entry.lanes:
            closed = self.lanes[name].closed_ts
            if closed is not None and newest > closed:
                return f"a file in it was modified after lane {name} closed"
        return None

    def index_keep(self, lane: Lane) -> str | None:
        for run, what in lane.rundirs:
            if what == "gone":
                continue
            if what.keep:
                return f"run directory {run} is kept: {what.keep}"
        return None

    # --- the listing

    def owner(self, entry: Entry) -> str | None:
        handled = [name for name in sorted(entry.lanes) if name in self.handled_names]
        return handled[0] if handled else None

    def handled(self) -> list[Lane]:
        selected = [lane for lane in self.lanes.values() if lane.selected]
        self.whole_lanes = sorted((lane for lane in selected if lane.whole), key=lambda l: l.name)
        found = [lane for lane in selected if not lane.whole and lane.entries]
        found.sort(key=lambda l: l.name)
        self.handled_names = {lane.name for lane in found}
        return found

    def reported(self, handled) -> list[tuple[str, Entry]]:
        out, seen = [], set()
        for lane in handled:
            for entry in lane.entries:
                if entry.path not in seen and self.owner(entry) == lane.name:
                    seen.add(entry.path)
                    out.append((lane.name, entry))
        return out

    def other_records(self, handled) -> list[str]:
        """Each other leftover record that names a handled lane, or cannot be read."""
        found = []
        directory = self.main / LEFTOVER
        if not directory.is_dir():
            return found
        paths = {lane.name: {e.path for e in lane.entries} for lane in handled}
        for record in sorted(directory.glob("*.json")):
            if record.name == CLOSED_LANES_RECORD.name:
                continue
            try:
                data = json.loads(record.read_text(encoding="utf-8"))
                kept = data.get("kept") or []
                row = data.get("row")
                items = [item for item in kept if isinstance(item, dict)]
            except (OSError, ValueError, AttributeError) as exc:
                found.append(f"{record}: cannot be read, so it may name a lane handled here: {exc}")
                continue
            named = []
            for lane in handled:
                if row is not None and row in lane.rows:
                    named.append(lane.name)
                elif any(item.get("completed_lane") == lane.name for item in items):
                    named.append(lane.name)
                elif any(self.item_names(item.get("path"), lane, paths[lane.name]) for item in items):
                    named.append(lane.name)
            if named:
                found.append(f"{record}: names lane {', '.join(named)}")
        return found

    @staticmethod
    def item_names(path, lane: Lane, lane_paths) -> bool:
        if not isinstance(path, str):
            return False
        if path.endswith(f"lane/{lane.name}"):
            return True
        where = norm_path(path) if path.startswith(("/", "~")) else None
        return where is not None and any(where == p or where.startswith(p.rstrip("/") + "/")
                                         for p in lane_paths)

    def sizes(self, paths) -> tuple[int, int]:
        """The bytes the paths take as du counts them, and the files not measured."""
        total, unmeasured, seen = 0, 0, set()

        def count(path):
            nonlocal total, unmeasured
            try:
                info = os.lstat(path)
            except OSError:
                unmeasured += 1
                return None
            if (info.st_dev, info.st_ino) not in seen:
                seen.add((info.st_dev, info.st_ino))
                total += info.st_blocks * 512
            return info

        for path in paths:
            info = count(path)
            if info is not None and stat.S_ISDIR(info.st_mode):
                for top, directories, files in os.walk(path, onerror=lambda exc: None):
                    for name in directories + files:
                        count(os.path.join(top, name))
        return total, unmeasured

    def list_plan(self, handled) -> int:
        reported = self.reported(handled)
        removing = [e for _, e in reported if not e.keep]
        keeping = [(n, e) for n, e in reported if e.keep]
        others = self.other_records(handled)
        plan = {"lanes": {}, "kept_whole": {lane.name: "; ".join(lane.whole) for lane in self.whole_lanes}}
        for lane in handled:
            mine = [(n, e) for n, e in reported if n == lane.name]
            plan["lanes"][lane.name] = {"remove": [e.path for _, e in mine if not e.keep],
                                        "keep": [{"path": e.path, "reason": e.keep} for _, e in mine if e.keep]}
            print(f"lane {lane.name}:")
            for _, e in mine:
                print(f"  {'keep  ' if e.keep else 'remove'} {e.path}" + (f" ({e.keep})" if e.keep else ""))
        for lane in self.whole_lanes:
            print(f"lane {lane.name} kept whole: {'; '.join(lane.whole)}")
        for line in others:
            print(f"another leftover record: {line}")
        size, unmeasured = self.sizes([e.path for e in removing])
        print(f"totals: {len(handled)} lanes to handle, {len(self.whole_lanes)} lanes kept whole, "
              f"{len(removing)} paths to remove taking {size} bytes of space as du counts it "
              f"(space taken, not space freed; {unmeasured} files not measured), {len(keeping)} paths kept")
        try:
            atomic_write_json(self.plan, plan)
        except OSError as exc:
            raise ClosedLanesError(f"plan {self.plan} cannot be written: {exc}") from exc
        return 1 if (keeping or self.whole_lanes or others) else 0

    # --- the removal

    def remove(self, handled) -> int:
        reported = self.reported(handled)
        produced = {e.path for e in self.entries.values() if any(self.lanes[n].selected for n in e.lanes)}
        for path in sorted(self.file_remove - produced):
            print(f"row-material: closed-lanes: {path} is named by the plan but no longer produced")
        order = {"temp": 1, "index": 2, "journal": 3}
        for lane_name, entry in sorted(reported, key=lambda pair: order.get(pair[1].kind, 0)):
            if entry.keep:
                continue
            if entry.kind == "temp":
                gone = [p for n in entry.lanes for p in self.lanes[n].entries if p.kind == "project" and p.keep]
                if gone:
                    entry.keep = f"a project directory of lane {lane_name} is kept: {gone[0].path}"
                    continue
            if entry.kind == "index":
                left = [run for lane in (self.lanes[n] for n in entry.lanes) for run, _ in lane.rundirs
                        if os.path.lexists(run)]
                if left:
                    entry.keep = f"run directory {left[0]} is still there"
                    continue
            if entry.kind == "journal":
                other = [p for p in self.lanes[lane_name].entries if p.kind != "journal" and p.keep]
                if other:
                    entry.keep = f"another path of the lane is kept: {other[0].path}"
                    continue
            if not os.path.lexists(entry.path):
                print(f"row-material: closed-lanes: {entry.path} is already gone")
                continue
            try:
                if os.path.isdir(entry.path) and not os.path.islink(entry.path):
                    shutil.rmtree(entry.path)
                else:
                    os.unlink(entry.path)
            except OSError as exc:
                entry.keep = str(exc)
                continue
            print(f"row-material: closed-lanes: removed {entry.path}")
        kept = [dict(path=e.path, reason=e.keep, lane=n) for n, e in reported if e.keep]
        kept += [dict(path=f"lane/{lane.name}", reason="kept whole: " + "; ".join(lane.whole), lane=lane.name)
                 for lane in self.whole_lanes]
        for item in kept:
            print(f"row-material: closed-lanes: kept {item['path']} ({item['reason']})")
        for line in self.other_records(handled):
            print(f"row-material: closed-lanes: another leftover record, left as it is: {line}")
        record = self.main / CLOSED_LANES_RECORD
        try:
            if kept:
                atomic_write_json(record, dict(kept=kept, command=self.command))
            else:
                record.unlink(missing_ok=True)
        except OSError as exc:
            raise ClosedLanesError(f"{record} cannot be written, so what was kept is in this report only: {exc}") from exc
        return 1 if kept else 0


def main(argv=None) -> int:
    parser = OneLineParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    remove = sub.add_parser("remove", help="remove the material of ended rows")
    remove.add_argument("--repo", default=".")
    remove.add_argument("--row", action="append", required=True)
    remove.add_argument("--stop", action="append", default=[], metavar="PID:START",
                        help="a Supervisor step's launch to stop first: its process id and start time")
    again = sub.add_parser("retry", help="retry the material kept by earlier removals")
    again.add_argument("--repo", default=".")
    given_up = sub.add_parser("stop-investigation", help="remove an investigation given up, keeping its idea row")
    given_up.add_argument("--repo", default=".")
    given_up.add_argument("--name", required=True)
    given_up.add_argument("--row", help="its idea row, for a run after its status.json is gone")
    given_up.add_argument("--summary", help="what is to be kept of what the investigation learned")
    closed = sub.add_parser("closed-lanes", help="remove what lanes closed earlier left")
    closed.add_argument("--repo", default=".")
    closed.add_argument("--dry-run", action="store_true",
                        help="list what would be removed and kept, and write the plan FILE")
    closed.add_argument("--plan", required=True, help="the plan FILE --dry-run writes and a real run reads")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
    if args.command == "closed-lanes":
        return ClosedLanes(repo, args.plan, args.dry_run).run()
    if args.command == "stop-investigation":
        return stop_investigation(repo, args.name, args.summary, args.row)
    if args.command == "remove":
        main_tree = records.main_checkout(repo)
        live = [r for r in args.row if row_status(main_tree, r) not in TERMINAL]
        if live:
            print("row-material: not ended, nothing removed: " + ", ".join(live), file=sys.stderr)
            return 2
        steps = []
        for text in args.stop:
            pid, _, start = text.partition(":")
            steps.append((int(pid), start))
        done = remove_rows(repo, args.row, steps=steps)
    else:
        done = retry(repo)
    return 1 if any(r.kept for r in done) else 0


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
