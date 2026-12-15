#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser

HERE = Path(__file__).resolve().parent
RECEIPT_ROOT = "_dev/farm/"
SCRATCH_PATH = Path("harness/workers/scripts/scratch.py")


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"close-lane: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(repo)) + args,
                          capture_output=True, text=True)


class CommitError(RuntimeError):
    pass


class BranchDeleteError(RuntimeError):
    pass






def branch_ref(repo: Path) -> str:
    result = _git(repo, "symbolic-ref", "--quiet", "HEAD")
    if result.returncode:
        raise CommitError("refusing to commit on a detached HEAD")
    return result.stdout.strip()








def _is_receipt_path(status_line: str) -> bool:
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def recovery_command(repo: Path, registry: Path, lane: str,
                     option: str = "--claude-project-only") -> str:
    return shlex.join(["python3", str(HERE / "close_lane.py"), lane,
                       "--repo", str(repo), "--registry", str(registry.resolve()),
                       option])








def unfinished_row(repo: Path, entry) -> str:
    import records
    import todo_v3
    main = records.main_checkout(repo)
    if not entry.row_id:
        return ""
    states = records.row_states(main).get(entry.row_id)
    status = states[-1][1].get("status") if states else None
    if status in todo_v3.TERMINAL:
        return ""
    return (f"its row {entry.row_id} is {status or 'without a state record'} in {main}, "
            f"and a lane of an unfinished row is not closed by hand, so end the row's work "
            f"with a reason, which closes this lane itself: "
            f"{todo_v3.drop_command(main, entry.row_id)}")


def has_receipts(worktree: Path) -> bool:
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    return any(_is_receipt_path(line) for line in status.stdout.splitlines()
               if line.strip())


def landed_judged(repo: Path, lane: str, target: str) -> tuple[str, str]:
    integrate = _load("integrate")
    try:
        path = integrate.pr_journal(repo, lane)
        if not path.is_file():
            return "", ""
        journal = json.loads(path.read_text())
        config = integrate.repo_policy().settings(repo, required=True)
        if integrate.lane_landed(repo, config, target, lane, journal):
            return journal.get("judged") or "", ""
    except ValueError as exc:
        return "", str(exc)
    return "", ""


def worktree_issues(worktree: Path, target: str, abandon: bool = False,
                    discard: bool = False, judged: str = "") -> list[str]:
    issues: list[str] = []
    since = judged or target
    unmerged = _git(worktree, "rev-list", "--count", f"{since}..HEAD")
    if unmerged.returncode != 0:
        return [f"cannot compare against {since}: {unmerged.stderr.strip()}"]
    count = unmerged.stdout.strip()
    if count != "0" and not abandon and not discard:
        log = _git(worktree, "log", "--oneline", f"{since}..HEAD").stdout
        issues.append(
            f"{count} commit(s) are not in {since}, so removing the worktree "
            f"abandons them:\n" + "\n".join(f"    {l}" for l in log.splitlines()))
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        return issues + [f"cannot read status: {status.stderr.strip()}"]
    dirty = [line for line in status.stdout.splitlines()
             if line.strip() and not _is_receipt_path(line)]
    if dirty and not discard:
        issues.append("uncommitted changes outside the receipt tree:\n"
                      + "\n".join(f"    {line}" for line in dirty))
    return issues


def force_delete(repo: Path, branch: str, ref: str, tip: str) -> None:
    worktrees = _git(repo, "worktree", "list", "--porcelain")
    if worktrees.returncode or f"branch {ref}" in worktrees.stdout.splitlines():
        raise BranchDeleteError(
            f"cannot certify branch {branch} is not checked out")
    deleted = _git(repo, "update-ref", "--no-deref", "-d", ref, tip)
    if deleted.returncode:
        reason = " ".join(deleted.stderr.split())
        raise BranchDeleteError(
            f"branch {branch} moved or deletion refused: {reason}")
    configured = _git(repo, "config", "--remove-section", f"branch.{branch}")
    if configured.returncode not in (0, 128):
        print(f"close-lane: WARNING: branch deleted but config cleanup failed: "
              f"{configured.stderr.strip()}", file=sys.stderr)


def delete_lane_branch(repo: Path, branch: str, target: str,
                       abandoned_tip: str = "", judged: str = "", unread: str = "") -> str:
    ref = f"refs/heads/{branch}"
    exists = _git(repo, "show-ref", "--verify", "--quiet", ref)
    if exists.returncode != 0:
        if abandoned_tip:
            raise BranchDeleteError(f"branch {branch} does not exist or cannot be read")
        return f"branch kept: {branch} (branch does not exist or cannot be read)"
    if abandoned_tip:
        force_delete(repo, branch, ref, abandoned_tip)
        return f"branch deleted: {branch}"
    else:
        unmerged = _git(repo, "rev-list", "--count", f"{target}..{ref}")
        if unmerged.returncode != 0 or unmerged.stdout.strip() != "0":
            tip = _git(repo, "rev-parse", "--verify", ref)
            if judged and not tip.returncode and tip.stdout.strip() == judged:
                try:
                    force_delete(repo, branch, ref, judged)
                except BranchDeleteError as exc:
                    return f"branch kept: {branch} ({exc})"
                return f"branch deleted: {branch}"
            if unread:
                return f"branch kept: {branch} ({unread})"
            reason = ("commits are not in " + target if unmerged.returncode == 0
                      else "cannot compare against " + target)
            return f"branch kept: {branch} ({reason})"
    deleted = _git(repo, "branch", "-d", "--", branch)
    if deleted.returncode != 0:
        reason = " ".join(deleted.stderr.split()) or "git branch -d refused"
        return f"branch kept: {branch} ({reason})"
    return f"branch deleted: {branch}"


def herdr_cleanup_script(worktree: Path) -> Path:
    install = HERE.parents[1]
    if install.is_relative_to(worktree):
        result = _git(install, "worktree", "list", "--porcelain")
        first = result.stdout.splitlines()[0] if result.stdout else ""
        if result.returncode or not first.startswith("worktree "):
            raise OSError("cannot locate the cleanup installation's main worktree")
        install = Path(first[len("worktree "):]).resolve()
    script = (install / SCRATCH_PATH).resolve()
    if script.is_relative_to(worktree) or not script.is_file():
        raise OSError(f"cleanup script must exist outside {worktree}: {script}")
    return script


def close_herdr_runs(repo: Path, lane: str, script: Path) -> str:
    argv = [sys.executable, str(script), "lane", "--lane", lane, "--repo", str(repo)]
    result = subprocess.run(argv, capture_output=True, text=True)
    if result.returncode == 0:
        return ""
    return (f"herdr runs tied to the lane were kept: "
            f"{(result.stdout or result.stderr).strip()}\nRun: {shlex.join(argv)}")


def lane_work(repo: Path, lane: str, worktree: Path):
    import records
    import work_marks
    return work_marks.lane_work(records.main_checkout(repo), lane, worktree)


def end_lane_work(repo: Path, lane: str, worktree: Path, script: Path) -> str:
    import work_marks
    work = lane_work(repo, lane, worktree)
    try:
        work_marks.begin_ending(work)
    except work_marks.Ending as exc:
        return str(exc)
    runs_problem = close_herdr_runs(repo, lane, script)
    if runs_problem:
        return runs_problem
    problems = work_marks.agents_ended(work, work_marks.lane_ledgers(work.root, lane))
    if not problems:
        problems = work_marks.end_processes(work)
    return "; ".join(problems)


def live_worker_tabs(repo: Path, lane: str, script: Path) -> list[str]:
    argv = [sys.executable, str(script), "lane", "--lane", lane,
            "--repo", str(repo), "--check-only"]
    result = subprocess.run(argv, capture_output=True, text=True)
    try:
        envelope = json.loads(result.stdout)
        payload = envelope.get("result", envelope.get("error", envelope))
        kept = payload["kept"]
        found = [(entry, re.findall(r"\bworker tab (\S+) is working\b", entry["reason"]))
                 for entry in kept]
        tabs = [tab for _, named in found for tab in named]
        unread = [f"{entry['run']}: {entry['reason']}" for entry, named in found if not named]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise OSError(f"cannot check lane worker tabs: "
                      f"{(result.stdout or result.stderr).strip()}") from exc
    for run in unread:
        print(f"close-lane: worker tabs not checked: {run}", file=sys.stderr)
    return list(dict.fromkeys(tabs))


def claude_project_name(worktree: Path) -> str:
    raw = str(worktree).encode("utf-16-le", errors="surrogatepass")
    units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
    slug = "".join(chr(c) if (48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122)
                   else "-" for c in units)
    if len(slug) <= 200:
        return slug
    hashed = 0
    for c in units:
        hashed = (31 * hashed + c) & 0xffffffff
    hashed = abs(hashed if hashed < 0x80000000 else hashed - 0x100000000)
    suffix = ""
    while hashed:
        hashed, digit = divmod(hashed, 36)
        suffix = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + suffix
    return slug[:200] + "-" + (suffix or "0")


def claude_cwd_inside(cwd, worktree: Path) -> bool:
    return isinstance(cwd, str) and (cwd == str(worktree)
                                     or cwd.startswith(str(worktree).rstrip("/") + "/"))


def claude_project_owned(project: Path, worktree: Path) -> bool:
    index = project / "sessions-index.json"
    try:
        if json.loads(index.read_text(encoding="utf-8")).get("originalPath") == str(worktree):
            return True
    except (OSError, ValueError, AttributeError):
        pass
    for transcript in project.glob("*.jsonl"):
        try:
            with transcript.open(encoding="utf-8") as stream:
                for line in stream:
                    data = json.loads(line) if line.strip() else None
                    if isinstance(data, dict) and "cwd" in data:
                        if claude_cwd_inside(data["cwd"], worktree):
                            return True
                        break
        except (OSError, ValueError):
            continue
    return False


def claude_project_dirs(projects: Path, worktree: Path) -> list[Path]:
    name = claude_project_name(worktree)
    found = [projects / name]
    if len(name) > 200 and projects.is_dir() and not projects.is_symlink():
        stem = re.escape(name[:201])
        for candidate in sorted(projects.iterdir()):
            if (candidate.name != name and re.fullmatch(stem + r"[0-9a-z]+", candidate.name)
                    and not candidate.is_symlink() and candidate.is_dir()
                    and claude_project_owned(candidate, worktree)):
                found.append(candidate)
    return found


def claude_process(pid: int) -> bool:
    try:
        result = subprocess.run(["ps", "-p", str(pid), "-o", "args="],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return True
    if result.returncode:
        return bool(result.stderr.strip())
    return "claude" in result.stdout.lower()


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [s for item in value for s in _strings(item)]
    return []


def claude_session_names(text: str, project: Path, worktree: Path,
                         session_ids: set[str]) -> bool:
    try:
        values = _strings(json.loads(text))
    except ValueError:
        values = []
        if (str(worktree) in text or project.name in text
                or any(sid in text for sid in session_ids)):
            return True
    for value in values:
        if value in session_ids or value == project.name or value == str(worktree):
            return True
        if value.startswith("/") and claude_project_name(Path(value)) == project.name:
            return True
    return False


def claude_project_problem(project: Path, worktree: Path, config: Path) -> str:
    transcripts = sorted(project.rglob("*.jsonl"))
    session_ids = ({p.stem for p in transcripts}
                   | {p.name for p in project.iterdir()
                      if p.is_dir() and any(p.rglob("*.jsonl"))})
    owner = claude_project_owner(project, worktree, transcripts)
    if owner.startswith("another cwd owns"):
        return owner
    return claude_live_session(project, worktree, config, session_ids) or owner


def claude_live_session(project: Path, worktree: Path, config: Path, session_ids: set[str]) -> str:
    sessions = config / "sessions"
    if not sessions.is_dir():
        return f"cannot establish session liveness: {sessions} is missing"
    records = list(sessions.iterdir())
    for record in records:
        if not re.fullmatch(r"[0-9]+\.json", record.name):
            continue
        pid = int(record.stem)
        if pid <= 1:
            continue
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, OverflowError):
            continue
        except PermissionError:
            pass
        try:
            text = record.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        if (claude_session_names(text, project, worktree, session_ids)
                and claude_process(pid)):
            return f"live session pid={pid} ({record})"
    return ""


def codex_live_session(worktree: Path) -> str:
    root = str(HERE.parents[1])
    if root not in sys.path:
        sys.path.append(root)
    from harness.supervisor import store
    from harness.supervisor.supervisor import precise_start
    directory = store.state_directory()
    if not (directory / store.REGISTRY).exists():
        return ""
    try:
        connection = store.Store(directory, readonly=True)
        try:
            sessions = (json.loads(connection.read_state() or "{}").get("sessions") or {})
        finally:
            connection.close()
    except (OSError, ValueError, AttributeError, sqlite3.Error) as exc:
        return f"cannot establish Codex session liveness: the Supervisor's registry is unreadable: {exc}"
    real = os.path.realpath(worktree)
    for key, session in sessions.items():
        if not isinstance(session, dict) or session.get("runtime") != "codex" or session.get("liveness") == "closed":
            continue
        where = session.get("repository")
        pid, start = session.get("pid"), session.get("start")
        if not (isinstance(where, str) and pid and start):
            continue
        inside = os.path.realpath(where)
        if (inside == real or inside.startswith(real.rstrip("/") + "/")) and precise_start(pid) == start:
            return f"live Codex session {key} pid={pid} runs in {where}"
    return ""


def claude_project_owner(project: Path, worktree: Path, transcripts: list[Path]) -> str:
    owned = False
    index = project / "sessions-index.json"
    if index.exists():
        try:
            data = json.loads(index.read_text(encoding="utf-8"))
        except ValueError:
            return f"cannot establish project ownership: {index} is not JSON"
        if not isinstance(data, dict):
            return f"cannot establish project ownership: {index}"
        original = data.get("originalPath")
        if original is not None and original != str(worktree):
            return f"another cwd owns {index}: {original}"
        owned = original == str(worktree)
    unowned = []
    for transcript in transcripts:
        if transcript.is_symlink():
            return f"transcript is a symlink: {transcript}"
        with transcript.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except ValueError:
                    return f"cannot establish project ownership: {transcript} is not JSON lines"
                if isinstance(data, dict) and "cwd" in data:
                    if not claude_cwd_inside(data["cwd"], worktree):
                        return f"another cwd owns {transcript}: {data['cwd']}"
                    owned = True
                    break
            else:
                unowned.append(transcript)
    if not owned:
        if not any(p.is_file() or p.is_symlink() for p in project.rglob("*")):
            return ""
        if unowned:
            return f"cannot establish project ownership: {unowned[0]} names no cwd"
        return f"cannot establish project ownership: no record in {project} names a cwd"
    return ""


CLAUDE_PROJECT_SETTLED = ("another cwd owns", "cannot establish project ownership",
                          "transcript is a symlink")
CLAUDE_PROJECT_NO_RETRY = ", and a retry will not remove it"


CLAUDE_EXIT_GRACE = 10.0


def claude_temp_dir(worktree: Path) -> Path:
    base = Path(os.environ.get("CLAUDE_CODE_TMPDIR") or "/tmp")
    return base / f"claude-{os.getuid()}" / claude_project_name(Path(os.path.realpath(worktree)))


def remove_claude_temp(worktree: Path, then: str = "", hold: str = "") -> str:
    path = claude_temp_dir(worktree)
    try:
        if path.is_symlink() or not path.exists():
            return ""
        if hold:
            return f"Claude temporary tree kept: {path} ({hold}){then}"
        users = subprocess.run(["lsof", "-t", "+D", str(path)], capture_output=True, text=True)
        if users.stdout.strip():
            pid = users.stdout.split()[0]
            return f"Claude temporary tree kept: {path} (in use by pid {pid}){then}"
        shutil.rmtree(path)
    except OSError as exc:
        return f"Claude temporary tree kept: {path} ({exc}){then}"
    return ""


def claude_projects() -> Path:
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
    return config / "projects"


def close_claude_project(worktree: Path, retry: str = "", hold: str = "",
                         settled: list[str] | None = None) -> str:
    worktree = Path(os.path.realpath(worktree))
    projects = claude_projects()
    config = projects.parent
    then = f", and once the cause is gone, run: {retry}" if retry else ""
    deadline = time.monotonic() + CLAUDE_EXIT_GRACE
    try:
        candidates = claude_project_dirs(projects, worktree)
    except OSError as exc:
        return f"Claude project kept: {projects} ({exc}){then}"
    kept = [problem for problem in (
        remove_claude_project(project, projects, worktree, config, then, deadline, hold)
        for project in candidates) if problem]
    if not kept:
        kept = list(filter(None, [remove_claude_temp(worktree, then, hold)]))
    if settled is not None:
        settled.extend(problem for problem in kept if problem.endswith(CLAUDE_PROJECT_NO_RETRY))
        kept = [problem for problem in kept if not problem.endswith(CLAUDE_PROJECT_NO_RETRY)]
    return "; ".join(kept)


def remove_claude_project(project: Path, projects: Path, worktree: Path, config: Path,
                          then: str, deadline: float, hold: str = "") -> str:
    try:
        if not project.exists() and not project.is_symlink():
            return ""
        if hold:
            return f"Claude project kept: {project} ({hold}){then}"
        if projects.is_symlink() or project.is_symlink() or not project.is_dir():
            return (f"Claude project kept: {project} (not an unlinked project directory)"
                    f"{CLAUDE_PROJECT_NO_RETRY}")
        problem = claude_project_problem(project, worktree, config)
        while problem.startswith("live session") and time.monotonic() < deadline:
            time.sleep(0.25)
            problem = claude_project_problem(project, worktree, config)
        if problem.startswith(CLAUDE_PROJECT_SETTLED):
            return f"Claude project kept: {project} ({problem}){CLAUDE_PROJECT_NO_RETRY}"
        if problem:
            return f"Claude project kept: {project} ({problem}){then}"
        shutil.rmtree(project)
    except (OSError, ValueError, OverflowError) as exc:
        return f"Claude project kept: {project} ({exc}){then}"
    return ""


def end_kept(repo: Path, lane: str) -> str | None:
    sys.path.append(str(HERE))
    import kept
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode:
        return None
    try:
        return kept.end(Path(common.stdout.strip()).parent, lane)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        return f"the kept agent of lane {lane} was not ended: {exc}"


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(
        )
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--registry")
    parser.add_argument("--target", default="main")
    parser.add_argument("--now")
    parser.add_argument("--keep-worktree", action="store_true")
    parser.add_argument("--abandon", action="store_true")
    parser.add_argument("--readmit", action="store_true")
    parser.add_argument("--row-ended", action="store_true")
    parser.add_argument("--keep-branch", action="store_true")
    parser.add_argument("--after-merge", action="store_true")
    parser.add_argument("--no-commit", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--claude-project-only", action="store_true")
    args = parser.parse_args(argv)
    modes = [m for m in ("abandon", "readmit", "row_ended", "keep_branch", "after_merge",
                         "claude_project_only")
             if getattr(args, m) and not (m == "abandon" and args.after_merge)]
    if len(modes) > 1:
        parser.error("--" + " and --".join(m.replace("_", "-") for m in modes) + " cannot be combined")
    if args.keep_worktree and (args.abandon or args.readmit or args.row_ended or args.after_merge):
        parser.error("--keep-worktree cannot be combined with --abandon, --readmit, "
                     "--row-ended or --after-merge")
    row_ended = args.row_ended
    if row_ended:
        args.readmit = True
    if args.claude_project_only and (args.keep_worktree or args.check_only):
        parser.error("--claude-project-only cannot be combined with other modes")

    registry_mod = _load("registry")
    repo = Path(args.repo).resolve()
    registry = (Path(args.registry) if args.registry
                else registry_mod.registry_path(repo))

    try:
        entry = registry_mod.find(registry, args.lane)
    except registry_mod.RegistryError as exc:
        print(f"close-lane: {exc}", file=sys.stderr)
        return 2
    claude_retry = recovery_command(repo, registry, args.lane, "--claude-project-only")
    if args.claude_project_only:
        if not entry.closed_at:
            print(f"close-lane: lane {args.lane!r} is not closed, which --claude-project-only requires",
                  file=sys.stderr)
            return 2
        worktree = registry_mod.worktree_path(entry)
        try:
            runs_problem = close_herdr_runs(repo, args.lane, herdr_cleanup_script(worktree))
        except OSError as exc:
            runs_problem = f"herdr runs tied to the lane were not checked: {exc}"
        problem = close_claude_project(
            worktree, claude_retry,
            "herdr runs tied to the lane were kept" if runs_problem else "")
        if runs_problem:
            print(f"close-lane: {runs_problem}", file=sys.stderr)
        if problem:
            print(f"close-lane: {problem}", file=sys.stderr)
            return 1
        print(f"CLOSE-LANE-OK {args.lane} Claude project removed or absent")
        return 0
    if args.after_merge and not entry.closed_at:
        print(f"close-lane: lane {args.lane!r} has no close record in {registry}, and --after-merge removes "
              "only a lane its merged PR closed", file=sys.stderr)
        return 2
    if entry.closed_at and not args.after_merge:
        print(f"close-lane: lane {args.lane!r} was already closed at "
              f"{entry.closed_at}", file=sys.stderr)
        return 2
    if not (args.after_merge or args.readmit):
        refusal = unfinished_row(repo, entry)
        if refusal:
            print(f"close-lane: refusing {args.lane}: {refusal}", file=sys.stderr)
            return 2

    worktree = registry_mod.worktree_path(entry)
    branch = f"lane/{args.lane}"
    if args.readmit:
        tip = _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        if not tip.returncode:
            unlanded = _git(repo, "rev-list", "--count", f"{args.target}..{tip.stdout.strip()}")
            if unlanded.returncode:
                print(f"close-lane: cannot compare lane branch against {args.target}: "
                      f"{unlanded.stderr.strip()}", file=sys.stderr)
                return 1
            args.abandon = unlanded.stdout.strip() != "0"
    if (args.abandon or args.readmit) and not row_ended:
        try:
            tabs = live_worker_tabs(repo, args.lane, herdr_cleanup_script(worktree))
        except OSError as exc:
            print(f"close-lane: {exc}", file=sys.stderr)
            return 1
        if tabs:
            print(f"close-lane: refusing {'abandonment' if args.abandon else 'close'} of {args.lane}: "
                  "worker tabs are working: " + ", ".join(tabs), file=sys.stderr)
            return 1
    judged, unread = (landed_judged(repo, args.lane, args.target)
                      if args.after_merge else ("", ""))
    if unread:
        print(f"close-lane: the PR of {args.lane} could not be read: {unread}", file=sys.stderr)
    present = worktree.is_dir()
    if present:
        issues = worktree_issues(worktree, args.target, args.abandon or args.keep_branch,
                                 args.readmit, judged)
        if issues and worktree.is_dir():
            print(f"close-lane: refusing {args.lane} for {len(issues)} reason(s): " + ", ".join(issues),
                  file=sys.stderr)
            return 1
        if not args.keep_worktree:
            live = codex_live_session(worktree)
            if live:
                print(f"close-lane: refusing {args.lane}: {live}", file=sys.stderr)
                return 1
    else:
        print(f"close-lane: no worktree at {worktree}, so "
              + ("nothing is removed" if args.after_merge else "only the close is recorded"))

    abandoned = None
    abandoned_tip = ""
    if args.abandon:
        ref = f"refs/heads/{branch}"
        if present:
            checked_out = _git(worktree, "symbolic-ref", "--quiet", "HEAD")
            if (checked_out.returncode or checked_out.stdout.strip() != ref) and worktree.is_dir():
                print("close-lane: refusing abandonment: lane branch is not "
                      "checked out in its worktree", file=sys.stderr)
                return 1
        tip = _git(repo, "rev-parse", "--verify", ref)
        if tip.returncode:
            print(f"close-lane: cannot read lane branch: {tip.stderr.strip()}",
                  file=sys.stderr)
            return 1
        abandoned_tip = tip.stdout.strip()
        since = judged or args.target
        log = _git(repo, "log", "--format=%H %s", f"{since}..{abandoned_tip}")
        if log.returncode:
            print(f"close-lane: cannot compare against {since}: "
                  f"{log.stderr.strip()}", file=sys.stderr)
            return 1
        abandoned = [dict(zip(("hash", "subject"), line.split(" ", 1)))
                     for line in log.stdout.splitlines()]
        if not abandoned:
            print(f"close-lane: no commits outside {since}, so close this lane without --abandon",
                  file=sys.stderr)
            return 1
    if args.readmit and present:
        log = _git(worktree, "log", "--format=%H %s", f"{args.target}..HEAD")
        if log.returncode:
            print(f"close-lane: cannot compare against {args.target}: "
                  f"{log.stderr.strip()}", file=sys.stderr)
            return 1
        known = {c["hash"] for c in abandoned or []}
        extra = [dict(zip(("hash", "subject"), line.split(" ", 1)))
                 for line in log.stdout.splitlines() if line.split(" ", 1)[0] not in known]
        if extra:
            abandoned = (abandoned or []) + extra

    try:
        cleanup_script = herdr_cleanup_script(worktree)
    except OSError as exc:
        print(f"close-lane: {exc}", file=sys.stderr)
        return 1

    if args.check_only:
        print(f"CLOSE-LANE-OK {args.lane} (check-only, nothing written)")
        return 0

    kept_problem = end_kept(repo, args.lane)
    if kept_problem:
        print(f"close-lane: {kept_problem}", file=sys.stderr)

    if present and not args.keep_worktree:
        left = end_lane_work(repo, args.lane, worktree, cleanup_script)
        if left:
            print(f"close-lane: the worktree {worktree} is kept, and no close record is written: {left}",
                  file=sys.stderr)
            return 1

    when = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    branch_status = ""
    lane_checked_out = False
    if present and not args.keep_worktree:
        checked_out = _git(worktree, "symbolic-ref", "--quiet", "HEAD")
        lane_checked_out = (checked_out.returncode == 0
                            and checked_out.stdout.strip() == f"refs/heads/{branch}")
        taken = not worktree.is_dir()
        if args.abandon and not lane_checked_out and not taken:
            print("close-lane: refusing abandonment: lane branch is no longer "
                  "checked out in its worktree", file=sys.stderr)
            return 1
        if not taken:
            force = ["--force"] if args.readmit or has_receipts(worktree) else []
            removed = _git(repo, "worktree", "remove", *force, str(worktree))
            taken = removed.returncode != 0 and not worktree.is_dir()
            if removed.returncode != 0 and not taken:
                print(f"close-lane: git worktree remove failed, and no close record "
                      f"is written so the lane and the worktree stay in step: "
                      f"{removed.stderr.strip()}", file=sys.stderr)
                return 1
        if taken:
            print(f"close-lane: the worktree {worktree} was already removed by another removal of "
                  f"{args.lane}", file=sys.stderr)
    for commit in abandoned or []:
        print(f"close-lane: abandoning {commit['hash']} {commit['subject']}",
              file=sys.stderr, flush=True)
    if args.abandon:
        try:
            branch_status = delete_lane_branch(repo, branch, args.target, abandoned_tip)
        except BranchDeleteError as exc:
            if not _git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode:
                print(f"close-lane: abandonment failed with no close record written: {exc}",
                      file=sys.stderr)
                return 1
            branch_status = f"branch deleted: {branch} (by another removal of the lane)"
    record = None
    if not args.after_merge:
        extra = {}
        if abandoned is not None:
            extra["abandoned"] = abandoned
        if row_ended:
            extra["row_ended"] = True
        elif args.readmit:
            extra["readmit"] = True
        if args.keep_branch:
            extra["kept_branch"] = True
        import work_marks
        try:
            with work_marks.held(lane_work(repo, args.lane, worktree)):
                record = registry_mod.close(registry, args.lane, when, **extra)
        except (registry_mod.RegistryError, work_marks.Ending) as exc:
            closed = registry_mod.find(registry, args.lane).closed_at
            if not closed:
                print(f"close-lane: no close record was written: {exc}", file=sys.stderr)
                return 1
            print(f"close-lane: lane {args.lane} was closed by another removal of it at {closed}",
                  file=sys.stderr)
    runs_problem = "" if present and not args.keep_worktree else close_herdr_runs(repo, args.lane, cleanup_script)
    claude_settled = []
    claude_problem = close_claude_project(
        worktree, claude_retry,
        "herdr runs tied to the lane were kept" if runs_problem else "",
        claude_settled if args.after_merge else None)
    for problem in (runs_problem, claude_problem, *claude_settled):
        if problem:
            print(f"close-lane: lane closed, but {problem}", file=sys.stderr)
    if args.keep_branch:
        branch_status = f"branch kept: {branch}"
    elif not args.abandon and present and not args.keep_worktree:
        branch_status = (delete_lane_branch(repo, branch, args.target, judged=judged, unread=unread)
                         if lane_checked_out else
                         f"branch kept: {branch} (lane branch was not checked out)")
    elif args.after_merge and not args.abandon:
        branch_status = delete_lane_branch(repo, branch, args.target, judged=judged, unread=unread)
    print(f"CLOSE-LANE-OK {args.lane} closed_at={entry.closed_at or when}"
          + (f" record={record.name} (uncommitted, in {registry})" if record else " (no record written)")
          + ("" if args.keep_worktree or not present else f" worktree removed: {worktree}")
          + (f" {branch_status}" if branch_status else ""))
    if runs_problem or (args.after_merge and claude_problem):
        return 1
    return 0


if __name__ == "__main__":
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
