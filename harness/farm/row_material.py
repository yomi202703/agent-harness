#!/usr/bin/env python3
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import fcntl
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
sys.path.append(str(ROOT / "harness/workers/scripts"))
sys.path.append(str(HERE))
import investigation_lock
from mutation_guard import atomic_write_json
import records
from one_line_parser import OneLineParser
import row_save
import work_marks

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
WATCHER_GRACE_S = 60.0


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




def row_status(main: Path, row: str) -> str | None:
    states = records.row_states(main).get(row)
    return states[-1][1].get("status") if states else None


def ended_between(repo: Path, old: str, new: str) -> list[str]:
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




def investigation_provider(status):
    return status.get("provider") or status.get("runtime")


def leaves_review_process(name):
    import providers
    entry = providers.PROVIDERS.get(name)
    return bool(entry and entry.leaves_review_process)


class LookupFailed(RuntimeError):
    pass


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
    state = subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True)
    if state.returncode and state.stderr.strip():
        raise LookupFailed(f"ps -p {pid} failed: exit {state.returncode}: {state.stderr.strip()}")
    return state.stdout.lstrip().startswith("Z") or not alive(pid)


def _precise_start(pid: int) -> str | None:
    sys.path.insert(0, str(ROOT))
    from harness.supervisor.supervisor import precise_start
    return precise_start(pid)


def group_members(group: int) -> list[int]:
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
    holder = _precise_start(pid)
    if holder is not None and holder != start:
        return None
    return pid if group_members(pid) else None


def stop_groups(groups: set[int]) -> list[int]:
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
    done = subprocess.run(["lsof", "-w", *argv], capture_output=True, text=True, errors="replace")
    if done.returncode not in (0, 1) or (done.returncode == 1 and done.stderr.strip()):
        raise LookupFailed(f"lsof {' '.join(argv)} failed: exit {done.returncode}: {done.stderr.strip()}")
    return done


def working_directories(pids) -> dict[int, str]:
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




class Removal:
    def __init__(self, repo: Path, row: str, steps=()):
        self.main = records.main_checkout(Path(repo)).resolve()
        self.row = row
        self.steps = list(steps)
        self.removed: list[str] = []
        self.kept: list[dict] = []
        self.saved: list[str] = []
        self.keep_lane_tests = False
        self.common = records.common_dir(self.main)
        self.table = process_table()
        self.own = ancestors(os.getpid(), self.table) | {os.getpid()}
        self._held = None
        self.supervisor_ids: list[str] = []
        self.command = shlex.join([sys.executable, str(HERE / "row_material.py"), "remove",
                                   "--repo", str(self.main), "--row", row])
        self.retry_command = shlex.join([sys.executable, str(HERE / "row_material.py"), "retry",
                                         "--repo", str(self.main)])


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
        return work_marks.lane_ledgers(self.main, lane)

    def round_dirs(self, lane: str) -> list[Path]:
        rounds = self.main / ROUNDS
        found = [rounds / lane] if (rounds / lane).exists() else []
        if rounds.is_dir():
            found += sorted((p for p in rounds.glob(f"{lane}-c*")
                             if re.fullmatch(re.escape(lane) + r"-c\d+", p.name)),
                            key=lambda p: int(p.name.rsplit("-c", 1)[1]))
        return found


    def keep(self, path, reason: str):
        self.kept.append(dict(path=str(path), reason=reason))

    def lane_work(self, lane: str, worktree=None) -> "work_marks.Work | None":
        if worktree is None:
            entry = next((e for e in records.lanes(self.main) if e.get("lane") == lane and e.get("worktree")), None)
            if entry is None:
                return None
            worktree = entry["worktree"]
        return work_marks.lane_work(self.main, lane, Path(os.path.expanduser(str(worktree))))

    def begin_lane_ending(self, lane: str):
        work = self.lane_work(lane)
        if work is None:
            return None
        try:
            work_marks.begin_ending(work)
        except work_marks.Ending as exc:
            self.keep(work.path, f"the ending marker of lane {lane} was not put: {exc}")
        return work

    def end_work(self, work, ledgers) -> list[str]:
        problems = work_marks.agents_ended(work, ledgers)
        if not problems:
            problems = work_marks.end_processes(work)
        self._held = None
        return problems

    def end_lane(self, lane: str, work=None) -> bool:
        work = work or self.lane_work(lane)
        if work is None:
            return True
        problems = self.end_work(work, self.lane_ledgers(lane))
        for problem in problems:
            self.keep(work.path, problem)
        return not problems

    def held(self, path: Path) -> int | None:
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
            if not path.exists() and not path.is_symlink():
                self.removed.append(label or str(path))
                return
            self.keep(path, str(exc))
            return
        self.removed.append(label or str(path))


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
        if ledger.parent.name != "herdr" or ledger.parent.parent.parent != self.main / EXPLORE:
            return
        try:
            status = json.loads((ledger.parent.parent / "status.json").read_text(encoding="utf-8"))
            attempt = status["herdr"]["attempt_id"]
            import investigate
            investigate.bind_session(str(ledger), attempt)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
            pass

    def end_kept(self, lane: str):
        import kept
        try:
            problem = kept.end(self.main, lane, keep_tests=self.keep_lane_tests)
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
        groups = {g for pid, start in self.steps if (g := step_group(pid, start)) is not None} - {os.getpgrp()}
        if groups:
            for group in stop_groups(groups):
                self.keep(f"process group {group}", f"working for row {self.row} and did not stop")

    def stop_lane(self, lane: str):
        self.begin_lane_ending(lane)
        self.end_kept(lane)
        for ledger in self.lane_ledgers(lane):
            self.read_worker_ids(ledger)
            self.discard_tabs(ledger)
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
            if group in review_pids and not running and group != os.getpgrp() and alive(-group):
                targets.remove(group)
                for pid in targets.copy():
                    try:
                        if os.getpgid(pid) == group:
                            targets.remove(pid)
                    except ProcessLookupError:
                        targets.remove(pid)
                targets.add(-group)
            elif alive(-group) and (group not in table or exited(group)):
                leader_exited = True
                running.add(-group)
        if targets:
            running.update(stop(targets))
        for pid in sorted(running):
            label = f"process group {-pid}" if pid < 0 else f"pid {pid}"
            self.keep(label, f"bare check of {name} did not stop")
        bare_provider = status.get("bare_provider") or investigation_provider(status)
        orphaned_codex = (leaves_review_process(bare_provider) and isinstance(group, int)
                          and -group in running and (leader_exited or exited(group)))
        if orphaned_codex:
            running.remove(-group)
        return bool(running), orphaned_codex


    def close_open(self, entry: dict):
        lane = entry["lane"]
        worktree = Path(os.path.expanduser(entry.get("worktree", "")))
        if worktree.is_dir():
            if not self.end_lane(lane):
                return False
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, f"lane {lane} left open: its worktree is open by a running process"
                          + (f" (pid {pid})" if pid else " (cannot list open files)"))
                return False
            live = _load("close_lane").codex_live_session(worktree)
            if live:
                self.keep(worktree, f"lane {lane} left open: {live}")
                return False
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
            if not self.end_lane(lane):
                return
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, "open by a running process" + (f" (pid {pid})" if pid else ""))
                return
            live = _load("close_lane").codex_live_session(worktree)
            if live:
                self.keep(worktree, live)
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
            for suffix in (".txt", ".owner", ".author"):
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
            return
        if listed.returncode:
            self.keep(f"{config['remote']} {branch}", f"remote not readable: {listed.stderr.strip()[:300]}")
            return
        lease = []
        if landed:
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
        pushed = _git(self.main, "-c", f"remote.{config['remote']}.pushurl=", "push", "--quiet",
                      *lease, config["remote"], "--delete", branch)
        if pushed.returncode:
            self.keep(f"{config['remote']} {branch}", f"not deleted: {pushed.stderr.strip()[:300]}")
        else:
            self.removed.append(f"remote branch {config['remote']}/{branch}")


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

    def end_investigation(self, directory: Path) -> bool:
        work = work_marks.investigation_work(self.main, directory.name)
        ledgers = [directory / "herdr" / "ledger.json"]
        problems = self.end_work(work, ledgers)
        for problem in problems:
            self.keep(directory, problem)
        return not problems

    def trial_material(self, directory: Path) -> bool:
        tree = directory / "trial"
        existed = tree.exists() or tree.is_symlink()
        if why := self.remove_worktree(tree):
            self.keep(tree, f"the trial worktree was not removed: {why}")
            return False
        if existed:
            self.removed.append(str(tree))
        return True

    def remove_worktree(self, tree: Path) -> str | None:
        from narrow_path import registered, step_env
        def prune():
            return subprocess.run(["git", "-C", str(self.main), "worktree", "prune"],
                                  capture_output=True, text=True, env=step_env(), stdin=subprocess.DEVNULL)
        if registered(self.main, tree):
            subprocess.run(["git", "-C", str(self.main), "worktree", "remove", "--force", "--force", str(tree)],
                           capture_output=True, text=True, env=step_env(), stdin=subprocess.DEVNULL)
        if tree.exists() or tree.is_symlink():
            try:
                if tree.is_symlink() or not tree.is_dir():
                    tree.unlink()
                else:
                    shutil.rmtree(tree)
            except OSError as exc:
                prune()
                return str(exc)
        pruned = prune()
        if pruned.returncode:
            return pruned.stderr.strip()[-500:]
        return None

    def investigation_material(self, directory: Path, lanes=(), *,
                               tab_cleanup: subprocess.CompletedProcess[str] | None = None,
                               orphaned_codex: bool = False):
        scratch = directory / BARE_CODEX_SCRATCH
        has_scratch_index = scratch.is_file()
        ledger = directory / "herdr" / "ledger.json"
        status_path = directory / "status.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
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
        partial_cleanup = (scratch_kept or tab_pending
                           or (has_scratch_index and self.held(directory) is not None))
        if partial_cleanup:
            retained = {status_path, scratch, directory / investigation_lock.ENDING}
            if clones_kept:
                retained.add(clones)
            if tab_pending:
                retained.add(ledger)
            self.remove_path(directory, retain=retained)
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
        pending_reason = "investigation tab closure pending"
        if tab_pending and worktree.is_dir():
            self.keep(worktree, pending_reason)
        elif worktree.is_dir():
            pid = self.held(worktree)
            if pid is not None:
                self.keep(worktree, "open by a running process" + (f" (pid {pid})" if pid else ""))
                return False
            live = _load("close_lane").codex_live_session(worktree)
            if live:
                self.keep(worktree, live)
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


    def run(self, shared_lanes=()):
        self.stop_steps()
        with ExitStack() as pins:
            self.remove_material(pins, shared_lanes)
        if self.removed and self.supervisor_ids:
            self.drop_supervisor_work()
        self.settle()
        if not self.kept:
            row_save.complete(self.main, self.row)
        return self

    def remove_material(self, pins: ExitStack, shared_lanes=()):
        lanes = self.lanes()
        active = [entry for entry in lanes if entry["lane"] not in shared_lanes]
        config = _settings(self.main) if active else {}
        if any(entry.get("closed_at") for entry in active):
            integrate = _load("integrate")
            if config["service"] == "local":
                host = integrate.hosting(self.main, config)
                active = [entry for entry in active if not entry.get("closed_at") or not any(
                    pr["state"] == "merged" for pr in host.prs(f"lane/{entry['lane']}"))]
            else:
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
        self.keep_lane_tests = True
        for directory in self.investigations():
            with self.lock_investigation(directory) as identity:
                if identity is None:
                    continue
                status = json.loads((directory / "status.json").read_text(encoding="utf-8"))
                if status.get("idea_row") != self.row:
                    continue
                (directory / investigation_lock.ENDING).touch()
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
                table = process_table()
            bare_running, orphaned_codex = self.stop_investigation(directory, status, table)
            if bare_running or not self.end_investigation(directory):
                continue
            if self.trial_material(directory):
                stopped[directory] = (expected, tab_cleanup, orphaned_codex)
        active, stopped = self.save_work(active, lanes, stopped)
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

    def save_work(self, active: list[dict], lanes: list[dict], stopped: dict):
        directories = []
        for directory, (expected, _, _) in stopped.items():
            with self.lock_investigation(directory, expected=expected) as identity:
                if identity is not None:
                    directories.append(directory)
        stopped = {directory: stopped[directory] for directory in directories}
        try:
            saved, failed = row_save.save(self.main, self.row, active, lanes, directories)
        except Exception as exc:
            self.keep(self.main, f"nothing of row {self.row} removed, as its work was not saved: {exc}")
            return [], {}
        self.saved += saved
        unsaved_lanes, unsaved_directories = set(), set()
        for source, reason in failed:
            if isinstance(source, Path):
                unsaved_directories.add(source)
                self.keep(source, reason)
                continue
            if source.lane:
                unsaved_lanes.add(source.lane)
            if source.investigation:
                unsaved_directories.add(source.investigation)
            self.keep(source.label, reason)
        return ([entry for entry in active if entry["lane"] not in unsaved_lanes],
                {d: value for d, value in stopped.items() if d not in unsaved_directories})

    def drop_supervisor_work(self):
        try:
            sys.path.insert(0, str(ROOT))
            from harness.supervisor.supervisor import submit
            submit(dict(op="drop_work", ids=list(dict.fromkeys(self.supervisor_ids))))
        except Exception as exc:
            print(f"row-material: {self.row}: Supervisor work records not dropped: {exc}", file=sys.stderr)

    def settle(self, *, completed_lane=None):
        leftover = self.main / LEFTOVER / f"{self.row}.json"
        try:
            previous = json.loads(leftover.read_text(encoding="utf-8"))["kept"]
        except FileNotFoundError:
            previous = []
        kept = [item for item in previous if item.get("completed_lane") != completed_lane]
        kept.extend({**item, "completed_lane": completed_lane} if completed_lane else item
                    for item in self.kept)
        if kept:
            command = self.retry_command if any("completed_lane" in item for item in kept) else self.command
            atomic_write_json(leftover, dict(row=self.row, kept=kept, command=command))
        else:
            leftover.unlink(missing_ok=True)

    def report(self, stream=sys.stderr):
        if self.saved:
            where = row_save.destination(self.main, self.row)
            print(f"row-material: {self.row}: saved into {where}/ before removing:", file=stream)
            for item in self.saved:
                print(f"row-material: {self.row}: saved {item}", file=stream)
        for item in self.removed:
            print(f"row-material: {self.row}: removed {item}", file=stream)
        for item in self.kept:
            print(f"row-material: {self.row}: kept {item['path']} ({item['reason']}), "
                  f"so remove it with: {self.command}", file=stream)


def remove_rows(repo: Path, rows, *, shared_lanes=(), steps=()) -> list:
    from types import SimpleNamespace
    done = []
    for row in dict.fromkeys(rows):
        try:
            removal = Removal(repo, row, steps).run(shared_lanes)
        except Exception as exc:
            print(f"row-material: {row}: removal stopped: {exc}", file=sys.stderr)
            kept = [dict(path=row, reason=f"removal stopped: {exc}")]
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
    if worktree.is_dir():
        removal.end_lane(lane)
    if worktree.is_dir() and not removal.kept and (pid := removal.held(worktree)) is not None:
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
    parser = OneLineParser()
    sub = parser.add_subparsers(dest="command", required=True)
    remove = sub.add_parser("remove")
    remove.add_argument("--repo", default=".")
    remove.add_argument("--row", action="append", required=True)
    remove.add_argument("--stop", action="append", default=[], metavar="PID:START")
    again = sub.add_parser("retry")
    again.add_argument("--repo", default=".")
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()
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
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
