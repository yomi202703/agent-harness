#!/usr/bin/env python3
"""Close a lane: record that it is finished, and remove its worktree and branch.

A close writes the lane's close record (docs/lanes/closed/, scripts/records.py)
as a new file in the main checkout and commits nothing: a configured
repository keeps it under `_dev/farm/records/` there, which git ignores, and a
lane closed without a merge reaches main through `scripts/records.py carry`,
which commits and lands it (docs/specs/hands-off.md item 6,
docs/specs/controller-no-main.md item 6). A lane whose PR merged already
reads as closed by the close record the PR carried; --after-merge removes its
worktree, branch and runs the way a close does, writing no record and
committing nothing (item 6). --keep-branch closes a repair lane whose PR the
farm closed unmerged: its branch and commits stay for good, so commits outside
the target do not refuse it, while uncommitted changes still do.

A closed lane leaving its ref behind carries the same ambiguity the close
exists to remove, so its branch goes too when its commits are in the target.
Main never holds a landed lane's own commits (docs/specs/git-hooks.md item 2),
so a lane whose PR merged is known by its PR journal: `--after-merge` counts as
unlanded only the commits past the journal's `judged` head, and deletes the
branch when it still stands at that head. With --abandon too, on the owner's
word, it removes a landed lane whose branch moved past that head, force-deleting
the branch and naming the abandoned commits past it (git-hooks.md item 2).
--abandon, used on the owner's word for that lane, also closes unlanded work:
the branch is force-deleted only at its recorded tip, then the registry and close
commit retain full hashes and subjects for recovery. Uncommitted changes still
refuse the close, as do --no-commit and a lane with no unlanded commits.
--readmit is the close `scripts/todo_v3.py admit` makes when it readmits a
Spec its open lane holds: it abandons unlanded commits as
--abandon does, closes a lane without them as an ordinary close, and discards
uncommitted changes with the worktree; every other refusal stands.
--row-ended is the close the removal of an ended row's material makes for a
lane of that row still open (harness/farm/row_material.py,
docs/specs/work-placement.md item 3): it closes as --readmit does, but that
removal has already stopped the lane's working processes, so a working worker
tab does not refuse it; the close record carries `row_ended`.

Opening a lane was scripted from the first day; closing one never was. So every
lane ever opened read as open, and a worktree sitting next to the repository
after its commits had landed was indistinguishable from one still being written
in. The only way to tell was to walk into it and run `git log <target>..HEAD`,
which is what nobody does when they are reading the registry (d-ah-20261001-225937).

What this refuses, and why each refusal is the point rather than caution:

- A plain close, --abandon or --keep-branch of a lane whose row is neither done nor dropped
  in the main checkout. Such a row's work ends by its drop, which closes the
  lane itself; a lane closed by hand left its row open for a new lane
  (docs/specs/row-end.md item 1).
- A lane already closed, except for --after-merge. A second close record would
  hide when the worktree stopped being live.
- A worktree holding commits the target does not have. Removing it destroys
  them, and `git worktree remove` would not warn: the branch is still there, so
  nothing is reported lost until somebody looks for it. For a lane that has
  landed by its PR's merged state (integrate.lane_landed), main never holds the
  lane's own commits, so only the commits past the PR journal's `judged` head
  count (docs/specs/git-hooks.md item 2).
- A worktree holding uncommitted changes to tracked files. Same loss, less
  recoverable. Receipts are the one exception, exactly as `integrate.py` treats
  them: they are written untracked under `_dev/farm/receipts/<lane>/` by design
  and are consumed by the integration they certify.

Closing a lane also closes what was delegated in it: every herdr worker tab
still open in a run tied to the lane is closed and those runs' scratch is
removed, keeping their reports, ledgers, events and traces; a run with a live
worker or an open question is kept and named (harness/workers scratch.py,
d-ah-20261013-205244); a run whose herdr workspace no longer exists has no
open tab and is not kept for it.
The closed worktree's Claude Code project directory is also removed; a live
session (after a short wait for workers still exiting) or a kept herdr run
keeps it and is reported with the `--claude-project-only` command that removes
it later; ownership no record ties to the worktree keeps it and is reported as
a keep no retry will remove (d-ah-20261015-144840).

What it does not check is whether the lane's work was integrated *through the
farm* rather than landing some other way. The registry cannot see that, and the
commits being present in the target, or the lane's PR having merged, is the
observation that matters here.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

HERE = Path(__file__).resolve().parent
RECEIPT_ROOT = "_dev/farm/"
SCRATCH_PATH = Path("harness/workers/scripts/scratch.py")


def _load(name: str):
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"farm_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"close-lane: cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    # Registered before exec, for the same reason integrate.py does it: a
    # dataclass with lazy annotations resolves them through sys.modules.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(repo)) + args,
                          capture_output=True, text=True)


class CommitError(RuntimeError):
    """The close is not safely committed."""


class BranchDeleteError(RuntimeError):
    """Abandonment cannot be recorded while the lane branch remains."""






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
    """Why a hand close of this lane is refused, or "" (docs/specs/row-end.md item 1).

    A lane whose row is neither done nor dropped in the main checkout is
    closed only by the end of its row's work: the drop, which closes the
    row's open lane itself.
    """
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
            f"and a lane of an unfinished row is not closed by hand. End the row's work "
            f"with a reason instead; the drop closes this lane itself: "
            f"{todo_v3.drop_command(main, entry.row_id)}")


def has_receipts(worktree: Path) -> bool:
    """Whether anything untracked is sitting in the receipt tree."""
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    return any(_is_receipt_path(line) for line in status.stdout.splitlines()
               if line.strip())


def landed_judged(repo: Path, lane: str, target: str) -> tuple[str, str]:
    """(the journal's `judged` head, error) for a lane whose PR merged.

    The head is "" when the lane has not landed by the test `integrate.py`
    `lane_landed` makes of its PR journal, or has no journal. The error is
    the host's, when its PR could not be read.
    """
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
    """Why this worktree cannot be removed, or an empty list.

    discard, for a readmission's close, lets unlanded commits and uncommitted
    changes go with it. judged, the head of a lane whose PR merged, counts as
    unlanded only the commits past it."""
    issues: list[str] = []
    since = judged or target
    unmerged = _git(worktree, "rev-list", "--count", f"{since}..HEAD")
    if unmerged.returncode != 0:
        return [f"cannot compare against {since}: {unmerged.stderr.strip()}"]
    count = unmerged.stdout.strip()
    if count != "0" and not abandon and not discard:
        log = _git(worktree, "log", "--oneline", f"{since}..HEAD").stdout
        issues.append(
            f"{count} commit(s) are not in {since}; removing the worktree "
            f"abandons them:\n" + "\n".join(f"    {l}" for l in log.splitlines()))
    # --untracked-files=all for integrate.py's reason: collapsed to `?? _dev/`,
    # the receipt tree cannot be told from a stray file sitting beside it.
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
    """Delete `ref` only while it still stands at `tip`."""
    worktrees = _git(repo, "worktree", "list", "--porcelain")
    if worktrees.returncode or f"branch {ref}" in worktrees.stdout.splitlines():
        raise BranchDeleteError(
            f"cannot certify branch {branch} is not checked out")
    # Unlike branch -D, update-ref takes an expected old hash. This forces
    # deletion of unmerged work without deleting commits absent from the
    # record if a writer moves the branch after the worktree is removed.
    deleted = _git(repo, "update-ref", "--no-deref", "-d", ref, tip)
    if deleted.returncode:
        reason = " ".join(deleted.stderr.split())
        raise BranchDeleteError(
            f"branch {branch} moved or deletion refused: {reason}")
    # branch -D would also remove the branch's local configuration.
    configured = _git(repo, "config", "--remove-section", f"branch.{branch}")
    if configured.returncode not in (0, 128):
        print(f"close-lane: WARNING: branch deleted but config cleanup failed: "
              f"{configured.stderr.strip()}", file=sys.stderr)


def delete_lane_branch(repo: Path, branch: str, target: str,
                       abandoned_tip: str = "", judged: str = "", unread: str = "") -> str:
    """Delete landed work, or force-delete only the recorded abandoned tip.

    `judged` is the head of a lane whose PR merged: the branch standing at it
    is deleted too, though main does not hold it. `unread` is why that PR
    could not be read; the branch is then kept with it."""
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
    """Resolve cleanup before removal, outside the worktree being closed."""
    install = HERE.parents[1]
    if install.is_relative_to(worktree):
        # The code can be invoked from the very lane it removes. Use the
        # installation's main checkout, which survives landed and abandoned
        # lane closes, rather than the target repository (which may hold no code).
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
    """Close the lane's herdr worker tabs and remove its runs' scratch; a problem, or ""."""
    argv = [sys.executable, str(script), "lane", "--lane", lane, "--repo", str(repo)]
    result = subprocess.run(argv, capture_output=True, text=True)
    if result.returncode == 0:
        return ""
    return (f"herdr runs tied to the lane were kept: "
            f"{(result.stdout or result.stderr).strip()}\nRun: {shlex.join(argv)}")


def live_worker_tabs(repo: Path, lane: str, script: Path) -> list[str]:
    """Read the lane's working tabs without closing tabs or removing scratch."""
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
    # A run the check could not read names no working tab; the close keeps
    # and reports it, as it did before this check existed.
    for run in unread:
        print(f"close-lane: worker tabs not checked: {run}", file=sys.stderr)
    return list(dict.fromkeys(tabs))


def claude_project_name(worktree: Path) -> str:
    """Claude Code 2.1.301's Z0/ede: ASCII slug, 200 units, signed JS hash.

    JS replaces each UTF-16 code unit, including both halves of an astral
    character. Hash the original path, not the lossy slug.
    """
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
    """Whether a record's cwd is worktree or a directory inside it.

    A worker that cd's into its own worktree and starts a subagent writes a
    nested record whose cwd is that subdirectory; it is still the lane's.
    """
    return isinstance(cwd, str) and (cwd == str(worktree)
                                     or cwd.startswith(str(worktree).rstrip("/") + "/"))


def claude_project_owned(project: Path, worktree: Path) -> bool:
    """Whether a record in this directory names worktree as its original cwd."""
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
    """The directories Claude Code may have named for worktree.

    Past 200 units the name ends in a hash whose function differs between
    Claude Code builds (Node falls back to a JS string hash, the native Bun
    build uses Bun.hash), so a long path also matches any directory with the
    same 200-unit slug and a base-36 suffix whose own records name worktree.
    """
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
    """Whether a live pid still runs Claude Code, not a process that reused it.

    The native build runs as `claude`, the npm build as node on a claude-code
    script; either way its argv names claude. When ps cannot answer, assume
    it does, so an uninspectable process keeps the project.
    """
    try:
        result = subprocess.run(["ps", "-p", str(pid), "-o", "args="],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return True
    if result.returncode:
        return bool(result.stderr.strip())  # No such process prints nothing.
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
    """Whether a sessions/<pid>.json record ties its process to this project.

    Any value counts, not only cwd and sessionId, so a record in another
    shape is still judged by what it says; one that names neither this
    worktree, this project nor one of its sessions belongs to another.
    """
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
    """A reason to keep this exact directory, or empty when it can be removed."""
    # The removal deletes nested session data too (<session>/subagents/*.jsonl),
    # so every record under the directory is judged, and a session directory's
    # name counts as a session id alongside each record's stem. A subdirectory
    # holding no record (memory/, say) is not a session's, so its name is not.
    transcripts = sorted(project.rglob("*.jsonl"))
    session_ids = ({p.stem for p in transcripts}
                   | {p.name for p in project.iterdir()
                      if p.is_dir() and any(p.rglob("*.jsonl"))})
    # A transcript naming another cwd settles the keep: that project is not
    # this lane's, so a live session in it holds nothing of the lane's.
    owner = claude_project_owner(project, worktree, transcripts)
    if owner.startswith("another cwd owns"):
        return owner
    return claude_live_session(project, worktree, config, session_ids) or owner


def claude_live_session(project: Path, worktree: Path, config: Path, session_ids: set[str]) -> str:
    """A live Claude Code session tied to project, or empty when none is."""
    # Claude's sessions/<pid>.json includes cwd and sessionId for idle as well
    # as busy processes. Check ids too: a resumed session can have another cwd.
    # Without that directory no live session can be ruled out, so keep.
    sessions = config / "sessions"
    if not sessions.is_dir():
        return f"cannot establish session liveness: {sessions} is missing"
    records = list(sessions.iterdir())
    for record in records:
        if not re.fullmatch(r"[0-9]+\.json", record.name):
            continue
        pid = int(record.stem)
        if pid <= 1:
            continue  # No Claude Code process runs as pid 0 or 1.
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, OverflowError):
            continue  # Beyond the pid range no process can hold it.
        except PermissionError:
            pass  # A process we cannot inspect is still potentially live.
        try:
            text = record.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # Claude removed its registration while exiting.
        if (claude_session_names(text, project, worktree, session_ids)
                and claude_process(pid)):
            return f"live session pid={pid} ({record})"
    return ""


def claude_project_owner(project: Path, worktree: Path, transcripts: list[Path]) -> str:
    """A reason the records do not establish worktree as project's owner."""
    # Slugs are lossy: e.g. lane.a and lane-a share one directory. Never
    # remove a directory whose transcript identifies another original cwd.
    # A transcript with no cwd line (only summaries, say) names no owner: it
    # goes with a directory another record ties to this worktree, but alone
    # it may be another cwd's. Remove only when a record establishes this
    # worktree as the owner; a directory with no such record is kept.
    # A record that does not parse never changes on disk, so it settles the
    # keep as unestablished ownership rather than an error a retry could clear.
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
        # A directory holding no file holds no one's record: removing it
        # touches nothing another cwd keeps.
        if not any(p.is_file() or p.is_symlink() for p in project.rglob("*")):
            return ""
        if unowned:
            return f"cannot establish project ownership: {unowned[0]} names no cwd"
        return f"cannot establish project ownership: no record in {project} names a cwd"
    return ""


# Reasons that no later retry can clear: ownership is fixed by the records on
# disk, so a kept directory with one of these is reported without a retry.
CLAUDE_PROJECT_SETTLED = ("another cwd owns", "cannot establish project ownership",
                          "transcript is a symlink")
CLAUDE_PROJECT_NO_RETRY = "; a retry will not remove it"


# Closing a lane closes its worker tabs just before this check, and a claude
# worker may still be exiting then; wait this long for its sessions to end.
CLAUDE_EXIT_GRACE = 10.0


def claude_temp_dir(worktree: Path) -> Path:
    """Claude Code's per-session temporary tree of a cwd:
    `<tmp>/claude-<uid>/<project>/` (`/private/tmp/claude-<uid>/...` on macOS),
    one subdirectory per session run from that cwd."""
    base = Path(os.environ.get("CLAUDE_CODE_TMPDIR") or "/tmp")
    return base / f"claude-{os.getuid()}" / claude_project_name(Path(os.path.realpath(worktree)))


def remove_claude_temp(worktree: Path, then: str = "", hold: str = "") -> str:
    """Remove the worktree's Claude Code temporary tree; a kept reason, or "".

    It is kept with the project (hold), and while a process holds a file or
    its cwd under it (docs/specs/work-placement.md item 3)."""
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
    """Claude Code's project directory of this user's configuration."""
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
    return config / "projects"


def close_claude_project(worktree: Path, retry: str = "", hold: str = "",
                         settled: list[str] | None = None) -> str:
    """Remove only this closed lane's project; return a reported retention reason.

    hold names a reason to keep every candidate without removing any. The
    worktree's Claude Code temporary tree goes with the project, in the same
    close, and is kept whenever a project is kept
    (docs/specs/work-placement.md item 2).
    When supplied, settled receives the reports that need no retry.
    """
    # Claude Code names a project from its physical cwd (getcwd), so resolve
    # a registry path that reaches the worktree through a symlink.
    worktree = Path(os.path.realpath(worktree))
    projects = claude_projects()
    config = projects.parent
    then = f"; once the cause is gone, run: {retry}" if retry else ""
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
    """End what the lane keeps of its investigation, if it keeps anything."""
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
        description="Close a lane: record that it is finished, and take its "
                    "worktree away.")
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--registry", help="the tree holding the lane records "
                                           "(default: the main checkout of --repo)")
    parser.add_argument("--target", default="main",
                        help="the branch the lane's commits must already be in")
    parser.add_argument("--now", help="ISO8601, for tests")
    parser.add_argument("--keep-worktree", action="store_true",
                        help="record the close without removing the worktree")
    parser.add_argument("--abandon", action="store_true",
                        help="on the owner's word for this lane, record unlanded "
                             "commits, remove the worktree and force-delete its branch; "
                             "with --after-merge, name the commits past the merged PR's "
                             "judged head and write no record")
    parser.add_argument("--readmit", action="store_true",
                        help="the close admit makes when it readmits this lane's Spec: "
                             "abandon unlanded commits, discard uncommitted changes")
    parser.add_argument("--row-ended", action="store_true",
                        help="the close the removal of an ended row's material makes: "
                             "as --readmit, without refusing a working worker tab")
    parser.add_argument("--keep-branch", action="store_true",
                        help="close a lane whose branch is kept for good (a repair lane "
                             "whose PR was closed unmerged): its commits outside the "
                             "target do not refuse, its branch is left as it is")
    parser.add_argument("--after-merge", action="store_true",
                        help="remove the worktree, branch and runs of a lane its merged "
                             "PR already closed; writes no record")
    parser.add_argument("--no-commit", action="store_true",
                        help="accepted for older callers; no close commits anything")
    parser.add_argument("--check-only", action="store_true",
                        help="report what would stop the close and write nothing")
    parser.add_argument("--claude-project-only", action="store_true",
                        help="remove an already closed lane's Claude Code project "
                             "that its close kept")
    args = parser.parse_args(argv)
    # --after-merge --abandon is the owner's word for a landed lane whose
    # branch moved past the judged head (docs/specs/git-hooks.md item 2).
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
        # The row's end is the owner's word for this lane, as the readmission of
        # a Spec is; its working processes are already stopped.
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
        # The close kept the project with a kept herdr run, whose worker may
        # still be writing; recheck those runs and keep it while any remain.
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
    # --readmit stands for --row-ended too (set above); --after-merge and
    # both of these are the farm's routes, which hand the row on or follow its end.
    if not (args.after_merge or args.readmit):
        refusal = unfinished_row(repo, entry)
        if refusal:
            print(f"close-lane: refusing {args.lane}: {refusal}", file=sys.stderr)
            return 2

    worktree = registry_mod.worktree_path(entry)
    branch = f"lane/{args.lane}"
    if args.readmit:
        # The readmission is the word for this lane: unlanded commits are
        # abandoned, and a lane without them, or without a branch, closes as
        # an ordinary close.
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
        # A kept branch holds its commits, so they are not lost with the worktree.
        issues = worktree_issues(worktree, args.target, args.abandon or args.keep_branch,
                                 args.readmit, judged)
        if issues:
            print(f"close-lane: refusing {args.lane} for {len(issues)} reason(s): " + ", ".join(issues),
                  file=sys.stderr)
            return 1
    else:
        print(f"close-lane: no worktree at {worktree}; "
              + ("nothing to remove" if args.after_merge else "recording the close only"))

    abandoned = None
    abandoned_tip = ""
    if args.abandon:
        ref = f"refs/heads/{branch}"
        if present:
            checked_out = _git(worktree, "symbolic-ref", "--quiet", "HEAD")
            if checked_out.returncode or checked_out.stdout.strip() != ref:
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
        # The worktree's HEAD may hold commits off the lane branch; they are
        # discarded with the worktree, so their hashes are kept too.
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

    # The lane closes: its test run, its kept agent's tab and its lane tests go
    # first. A tab left open is reported and refuses no close
    # (docs/specs/keep-investigate.md item 1).
    kept_problem = end_kept(repo, args.lane)
    if kept_problem:
        print(f"close-lane: {kept_problem}", file=sys.stderr)

    when = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    branch_status = ""
    lane_checked_out = False
    if present and not args.keep_worktree:
        # open_lane.py creates exactly this ref. Do not delete a different
        # branch if someone has switched the worktree since opening the lane.
        checked_out = _git(worktree, "symbolic-ref", "--quiet", "HEAD")
        lane_checked_out = (checked_out.returncode == 0
                            and checked_out.stdout.strip() == f"refs/heads/{branch}")
        if args.abandon and not lane_checked_out:
            print("close-lane: refusing abandonment: lane branch is no longer "
                  "checked out in its worktree", file=sys.stderr)
            return 1
        # `git worktree remove` refuses any untracked file, and the receipt tree
        # is untracked by design -- integrate.py writes it there and reads it
        # back. --force is passed only for the state worktree_issues certified:
        # receipts present and nothing else uncommitted. A readmission's close
        # discards uncommitted changes with the worktree.
        force = ["--force"] if args.readmit or has_receipts(worktree) else []
        removed = _git(repo, "worktree", "remove", *force, str(worktree))
        if removed.returncode != 0:
            print(f"close-lane: git worktree remove failed, and no close record "
                  f"is written so the lane and the worktree stay in step: "
                  f"{removed.stderr.strip()}", file=sys.stderr)
            return 1
    for commit in abandoned or []:
        print(f"close-lane: abandoning {commit['hash']} {commit['subject']}",
              file=sys.stderr, flush=True)
    if args.abandon:
        try:
            branch_status = delete_lane_branch(repo, branch, args.target, abandoned_tip)
        except BranchDeleteError as exc:
            print(f"close-lane: abandonment failed with no close record written: {exc}",
                  file=sys.stderr)
            return 1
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
        record = registry_mod.close(registry, args.lane, when, **extra)
    runs_problem = close_herdr_runs(repo, args.lane, cleanup_script)
    # A run kept for a working worker may still be writing its transcript;
    # keep the project with it and name the retry (d-ah-20261015-144840).
    # --keep-worktree still closes the lane, so its project goes as well.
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
        # The worktree is already gone; the merged branch is still removed
        # (local-main-pr-only item 6). `git branch -d` keeps unmerged work.
        branch_status = delete_lane_branch(repo, branch, args.target, judged=judged, unread=unread)
    print(f"CLOSE-LANE-OK {args.lane} closed_at={entry.closed_at or when}"
          + (f" record={record.name} (uncommitted, in {registry})" if record else " (no record written)")
          + ("" if args.keep_worktree or not present else f" worktree removed: {worktree}")
          + (f" {branch_status}" if branch_status else ""))
    if runs_problem or (args.after_merge and claude_problem):
        return 1
    return 0


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
