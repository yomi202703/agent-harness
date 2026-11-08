#!/usr/bin/env python3
"""Close a lane: record that it is finished, and remove its worktree and branch.

By default, the close commits only its registry row and contract through a
private index, then synchronises those paths in the shared index. --no-commit
keeps the record-only behaviour. Concurrent commits are preserved with a
compare-and-swap branch update.
--commit-only retries that commit for an already closed row without closing
the lane again or changing its registry, worktree, or lane branch.

A closed lane leaving its ref behind carries the same ambiguity the close
exists to remove, so its branch goes too when its commits are in the target.
--abandon, used on the owner's word for that lane, also closes unlanded work:
the branch is force-deleted only at its recorded tip, then the registry and close
commit retain full hashes and subjects for recovery. Uncommitted changes still
refuse the close, as do --no-commit and a lane with no unlanded commits.
--readmit is the close `scripts/todo_v3.py admit` makes when the owner's
/adopt readmits a Spec its open lane holds: it abandons unlanded commits as
--abandon does, closes a lane without them as an ordinary close, and discards
uncommitted changes with the worktree; every other refusal stands. It does not
trigger the controller; admit does, once the readmission is written.

Opening a lane was scripted from the first day; closing one never was. So every
lane ever opened read as open, and a worktree sitting next to the repository
after its commits had landed was indistinguishable from one still being written
in. The only way to tell was to walk into it and run `git log <target>..HEAD`,
which is what nobody does when they are reading the registry (d-ah-20261001-225937).

What this refuses, and why each refusal is the point rather than caution:

- A lane already closed. The second close would overwrite the first timestamp,
  which is the only record of when the worktree stopped being live.
- A worktree holding commits the target does not have. Removing it destroys
  them, and `git worktree remove` would not warn: the branch is still there, so
  nothing is reported lost until somebody looks for it.
- A worktree holding uncommitted changes to tracked files. Same loss, less
  recoverable. Receipts are the one exception, exactly as `integrate.py` treats
  them: they are written untracked under `_dev/farm/receipts/<lane>/` by design
  and are consumed by the integration they certify.

Closing a lane also closes what was delegated in it: every herdr worker tab
still open in a run tied to the lane is closed and those runs' scratch is
removed, keeping their reports, ledgers, events and traces; a run with a live
worker or an open question is kept and named (herdr-ops scratch.py,
d-ah-20261013-205244).
The closed worktree's Claude Code project directory is also removed; a live
session (after a short wait for workers still exiting) or a kept herdr run
keeps it and is reported with the `--claude-project-only` command that removes
it later; ownership no record ties to the worktree keeps it and is reported as
a keep no retry will remove (d-ah-20261015-144840).

What it does not check is whether the lane's work was integrated *through the
farm* rather than landing some other way. The registry cannot see that, and the
commits being present in the target is the observation that matters here.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECEIPT_ROOT = "_dev/farm/"
SCRATCH_PATH = Path("skills/herdr-ops/scripts/scratch.py")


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


def _trigger_controller(repo: Path):
    # The caller's work is done; an install without a loadable controller
    # must not change its exit status.
    try:
        controller = _load("controller")
    except (Exception, SystemExit) as exc:
        print(f"close-lane: controller run not triggered: {exc}", file=sys.stderr)
        return
    controller.trigger(repo)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(repo)) + args,
                          capture_output=True, text=True)


class CommitError(RuntimeError):
    """The close is not safely committed."""


class BranchDeleteError(RuntimeError):
    """Abandonment cannot be recorded while the lane branch remains."""


def _commit_git(repo: Path, env: dict[str, str], *args: str,
                input: str | None = None) -> str:
    result = subprocess.run(("git", "-C", str(repo)) + args, env=env,
                            input=input, capture_output=True, text=True)
    if result.returncode:
        raise CommitError(f"git {shlex.join(args)}: {result.stderr.strip()}"
                          + (f"\n{result.stdout.strip()}" if result.stdout else ""))
    return result.stdout


def commit_paths(repo: Path, registry: Path, contract: str) -> tuple[str, str]:
    """Validate before removal; a private index can only hold repo-local paths."""
    try:
        registry_path = registry.resolve().relative_to(repo).as_posix()
        contract_path = (repo / contract).resolve().relative_to(repo).as_posix()
    except ValueError as exc:
        raise CommitError("registry and contract must be inside --repo; "
                          "use --no-commit for an external registry") from exc
    if not (repo / contract_path).is_file():
        raise CommitError(f"contract missing: {contract_path}")
    return registry_path, contract_path


def branch_ref(repo: Path) -> str:
    result = _git(repo, "symbolic-ref", "--quiet", "HEAD")
    if result.returncode:
        raise CommitError("refusing to commit on a detached HEAD")
    return result.stdout.strip()


def sync_index(repo: Path, paths: list[str]) -> None:
    # Ignore an inherited private index: this step repairs the shared index.
    env = dict(os.environ)
    env.pop("GIT_INDEX_FILE", None)
    lock = Path(_commit_git(repo, env, "rev-parse", "--git-path", "index.lock").strip())
    if not lock.is_absolute():
        lock = repo / lock
    for attempt in range(11):
        try:
            _commit_git(repo, env, "reset", "-q", "HEAD", "--", *paths)
            return
        except CommitError as exc:
            if lock.exists() and attempt < 10:
                time.sleep(0.1)
                continue
            command = shlex.join(["git", "-C", str(repo), "reset", "-q", "HEAD",
                                  "--", *paths])
            print(f"close-lane: WARNING: commit succeeded, shared index sync "
                  f"failed: {exc}\nRun: {command}", file=sys.stderr)
            return


def commit_close(repo: Path, paths: tuple[str, str], closed, registry_mod) -> str:
    """Commit only this lane's close row and its contract."""
    registry_path, contract_path = paths
    close_row = recorded_row(repo / registry_path, closed, registry_mod)
    body = ""
    if "abandoned" in close_row:
        body = ("\nAbandon this lane on the owner's word. Recover its "
                "unlanded commits by hash:\n"
                + "".join(f"{c['hash']} {c['subject']}\n"
                          for c in close_row["abandoned"]))
    return commit_row(repo, registry_path, close_row, f"farm: close {closed.lane}",
                      body=body, contract_path=contract_path)


def commit_row(repo: Path, registry_path: str, row: dict, subject: str,
               body: str = "", contract_path: str | None = None,
               append_only: bool = False) -> str:
    """Commit one registry row, and a contract if named, and nothing else.

    The row replaces the committed row of its lane, or is appended when the
    lane has none; with append_only a committed row of that lane refuses, which
    is open_lane.py's case. The tree is rebuilt from the branch tip on each
    compare-and-swap retry, so a concurrent commit is kept, not overwritten.

    commit-tree does not invoke commit hooks. Run the configured hooks ourselves
    with the private index, including the dispatcher and its overwrite guard.
    update-ref invokes reference-transaction normally. Hooks may inspect but
    must not expand this commit's path set by staging additional changes.
    """
    ref = branch_ref(repo)
    line = json.dumps(row, sort_keys=True) + "\n"
    with tempfile.TemporaryDirectory(prefix="farm-registry-index-") as temporary:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(temporary) / "index"),
               "GIT_EDITOR": ":"}
        message = Path(temporary) / "COMMIT_EDITMSG"
        for attempt in range(10):
            if branch_ref(repo) != ref:
                raise CommitError("HEAD switched branches during the commit")
            old = _commit_git(repo, env, "rev-parse", ref).strip()
            _commit_git(repo, env, "read-tree", old)
            exists = _commit_git(repo, env, "ls-tree", old, "--", registry_path)
            head_rows = (_commit_git(repo, env, "show", f"{old}:{registry_path}")
                         if exists else "")
            lines = head_rows.splitlines(keepends=True)
            found = False
            for i, existing in enumerate(lines):
                if existing.strip() and json.loads(existing).get("lane") == row["lane"]:
                    if append_only:
                        raise CommitError(f"lane {row['lane']!r} is already "
                                          f"registered in {ref}:{registry_path}")
                    lines[i] = line
                    found = True
            if not found:
                if lines and not lines[-1].endswith("\n"):
                    lines[-1] += "\n"
                lines.append(line)
            blob = _commit_git(repo, env, "hash-object", "-w", "--stdin",
                               input="".join(lines)).strip()
            mode = exists.split()[0] if exists else "100644"
            _commit_git(repo, env, "update-index", "--add", "--cacheinfo",
                        mode, blob, registry_path)
            changed_paths = [registry_path]
            if contract_path is not None:
                contract_blob = _commit_git(repo, env, "hash-object", "-w", "--",
                                            contract_path).strip()
                mode = ("100755" if (repo / contract_path).stat().st_mode & 0o111
                        else "100644")
                old_contract = _commit_git(repo, env, "ls-tree", old, "--",
                                           contract_path)
                if (not old_contract
                        or old_contract.split()[:3] != [mode, "blob", contract_blob]):
                    changed_paths.append(contract_path)
                _commit_git(repo, env, "update-index", "--add", "--cacheinfo",
                            mode, contract_blob, contract_path)
            tree = _commit_git(repo, env, "write-tree").strip()
            message.write_text(f"{subject}\n" + body, encoding="utf-8")
            for hook, hook_args in (("pre-commit", ()),
                                    ("prepare-commit-msg", (str(message), "message")),
                                    ("commit-msg", (str(message),))):
                _commit_git(repo, env, "hook", "run", "--ignore-missing", hook,
                            "--", *hook_args)
            if _commit_git(repo, env, "write-tree").strip() != tree:
                raise CommitError("commit hook changed the private index; refusing "
                                  "to include additional staged changes")
            new = _commit_git(repo, env, "commit-tree", tree, "-p", old,
                              "-F", str(message)).strip()
            if branch_ref(repo) != ref:
                raise CommitError("HEAD switched branches during the commit")
            try:
                _commit_git(repo, env, "update-ref", "-m", subject, ref, new, old)
            except CommitError:
                if _commit_git(repo, env, "rev-parse", ref).strip() != old:
                    continue
                raise
            sync_index(repo, changed_paths)
            try:
                _commit_git(repo, env, "hook", "run", "--ignore-missing", "post-commit")
            except CommitError as exc:
                # Like git commit, a post-commit hook cannot undo a commit.
                print(f"farm: WARNING: commit {new} succeeded; {exc}",
                      file=sys.stderr)
            return new
    raise CommitError(f"HEAD kept moving; {subject!r} was not committed")


def _is_receipt_path(status_line: str) -> bool:
    path = status_line[3:].strip().strip('"')
    return path.startswith(RECEIPT_ROOT) or path == RECEIPT_ROOT.rstrip("/")


def recovery_command(repo: Path, registry: Path, lane: str,
                     option: str = "--commit-only") -> str:
    return shlex.join(["python3", str(HERE / "close_lane.py"), lane,
                       "--repo", str(repo), "--registry", str(registry.resolve()),
                       option])


def recorded_row(registry: Path, entry, registry_mod) -> dict:
    """Keep abandonment metadata the shared registry reader does not expose."""
    row = json.loads(registry_mod._row(entry))
    for line in registry.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        stored = json.loads(line)
        if stored.get("lane") == entry.lane and "abandoned" in stored:
            row["abandoned"] = stored["abandoned"]
    return row


def record_close(registry: Path, lane: str, when: str, registry_mod,
                 abandoned: list[dict[str, str]] | None):
    """Edit only this row, preserving other lanes' abandonment records."""
    entry = registry_mod.find(registry, lane)
    if entry.closed_at:
        raise registry_mod.RegistryError(
            f"lane {lane!r} was already closed at {entry.closed_at}")
    lines = registry.read_text(encoding="utf-8").splitlines(keepends=True)
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("lane") == lane:
            row["closed_at"] = when
            if abandoned is not None:
                row["abandoned"] = abandoned
            lines[i] = json.dumps(row, sort_keys=True) + "\n"
    registry.write_text("".join(lines), encoding="utf-8")
    return registry_mod.find(registry, lane)


def closed_row_in_head(repo: Path, registry: Path, entry, registry_mod) -> bool:
    try:
        path = registry.resolve().relative_to(repo).as_posix()
    except ValueError:
        return False
    result = _git(repo, "show", f"HEAD:{path}")
    if result.returncode:
        return False
    row = recorded_row(registry, entry, registry_mod)
    try:
        return any(json.loads(line) == row for line in result.stdout.splitlines()
                   if line.strip())
    except json.JSONDecodeError:
        return False


def has_receipts(worktree: Path) -> bool:
    """Whether anything untracked is sitting in the receipt tree."""
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all")
    return any(_is_receipt_path(line) for line in status.stdout.splitlines()
               if line.strip())


def worktree_issues(worktree: Path, target: str, abandon: bool = False,
                    discard: bool = False) -> list[str]:
    """Why this worktree cannot be removed, or an empty list.

    discard, for a readmission's close, lets unlanded commits and uncommitted
    changes go with it."""
    issues: list[str] = []
    unmerged = _git(worktree, "rev-list", "--count", f"{target}..HEAD")
    if unmerged.returncode != 0:
        return [f"cannot compare against {target}: {unmerged.stderr.strip()}"]
    count = unmerged.stdout.strip()
    if count != "0" and not abandon and not discard:
        log = _git(worktree, "log", "--oneline", f"{target}..HEAD").stdout
        issues.append(
            f"{count} commit(s) are not in {target}; removing the worktree "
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


def delete_lane_branch(repo: Path, branch: str, target: str,
                       abandoned_tip: str = "") -> str:
    """Delete landed work, or force-delete only the recorded abandoned tip."""
    ref = f"refs/heads/{branch}"
    exists = _git(repo, "show-ref", "--verify", "--quiet", ref)
    if exists.returncode != 0:
        if abandoned_tip:
            raise BranchDeleteError(f"branch {branch} does not exist or cannot be read")
        return f"branch kept: {branch} (branch does not exist or cannot be read)"
    if abandoned_tip:
        worktrees = _git(repo, "worktree", "list", "--porcelain")
        if worktrees.returncode or f"branch {ref}" in worktrees.stdout.splitlines():
            raise BranchDeleteError(
                f"cannot certify branch {branch} is not checked out")
        # Unlike branch -D, update-ref takes an expected old hash. This forces
        # deletion of unmerged work without deleting commits absent from the
        # record if a writer moves the branch after the worktree is removed.
        deleted = _git(repo, "update-ref", "--no-deref", "-d", ref, abandoned_tip)
        if deleted.returncode:
            reason = " ".join(deleted.stderr.split())
            raise BranchDeleteError(
                f"branch {branch} moved or deletion refused: {reason}")
        # branch -D would also remove the branch's local configuration.
        configured = _git(repo, "config", "--remove-section", f"branch.{branch}")
        if configured.returncode not in (0, 128):
            print(f"close-lane: WARNING: branch deleted but config cleanup failed: "
                  f"{configured.stderr.strip()}", file=sys.stderr)
        return f"branch deleted: {branch}"
    else:
        unmerged = _git(repo, "rev-list", "--count", f"{target}..{ref}")
        if unmerged.returncode != 0 or unmerged.stdout.strip() != "0":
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


def close_claude_project(worktree: Path, retry: str = "", hold: str = "") -> str:
    """Remove only this closed lane's project; return a reported retention reason.

    hold names a reason to keep every candidate without removing any.
    """
    # Claude Code names a project from its physical cwd (getcwd), so resolve
    # a registry path that reaches the worktree through a symlink.
    worktree = Path(os.path.realpath(worktree))
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()
    projects = config / "projects"
    then = f"; once the cause is gone, run: {retry}" if retry else ""
    deadline = time.monotonic() + CLAUDE_EXIT_GRACE
    try:
        candidates = claude_project_dirs(projects, worktree)
    except OSError as exc:
        return f"Claude project kept: {projects} ({exc}){then}"
    return "; ".join(filter(None, (
        remove_claude_project(project, projects, worktree, config, then, deadline, hold)
        for project in candidates)))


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Close a lane: record that it is finished, and take its "
                    "worktree away.")
    parser.add_argument("lane")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--registry", help="default: <repo>/contracts/lanes.jsonl")
    parser.add_argument("--target", default="main",
                        help="the branch the lane's commits must already be in")
    parser.add_argument("--now", help="ISO8601, for tests")
    parser.add_argument("--keep-worktree", action="store_true",
                        help="record the close without removing the worktree")
    parser.add_argument("--abandon", action="store_true",
                        help="on the owner's word for this lane, record unlanded "
                             "commits, remove the worktree and force-delete its branch")
    parser.add_argument("--readmit", action="store_true",
                        help="the close admit makes on the owner's /adopt readmitting "
                             "this lane's Spec: abandon unlanded commits, discard "
                             "uncommitted changes, do not trigger the controller")
    parser.add_argument("--no-commit", action="store_true",
                        help="record the close without committing it (legacy behaviour)")
    parser.add_argument("--commit-only", action="store_true",
                        help="commit an already closed row and contract without closing again")
    parser.add_argument("--check-only", action="store_true",
                        help="report what would stop the close and write nothing")
    parser.add_argument("--claude-project-only", action="store_true",
                        help="remove an already closed lane's Claude Code project "
                             "that its close kept")
    args = parser.parse_args(argv)
    if args.claude_project_only and (args.abandon or args.keep_worktree or args.no_commit
                                     or args.commit_only or args.check_only):
        parser.error("--claude-project-only cannot be combined with other modes")
    if args.abandon and (args.keep_worktree or args.commit_only or args.no_commit):
        parser.error("--abandon cannot be combined with --keep-worktree, "
                     "--commit-only or --no-commit")
    if args.readmit and (args.abandon or args.keep_worktree or args.commit_only
                         or args.no_commit or args.claude_project_only):
        parser.error("--readmit cannot be combined with --abandon, --keep-worktree, "
                     "--commit-only, --no-commit or --claude-project-only")
    if args.commit_only and (args.no_commit or args.check_only or args.keep_worktree):
        parser.error("--commit-only cannot be combined with --no-commit, "
                     "--check-only or --keep-worktree")

    registry_mod = _load("registry")
    repo = Path(args.repo).resolve()
    registry = (Path(args.registry) if args.registry
                else registry_mod.registry_path(repo))

    try:
        entry = registry_mod.find(registry, args.lane)
    except registry_mod.RegistryError as exc:
        print(f"close-lane: {exc}", file=sys.stderr)
        return 2
    recovery = recovery_command(repo, registry, args.lane)
    claude_retry = recovery_command(repo, registry, args.lane, "--claude-project-only")
    if args.claude_project_only:
        if not entry.closed_at:
            print(f"close-lane: lane {args.lane!r} is not closed; "
                  "--claude-project-only requires a closed row", file=sys.stderr)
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
    if args.commit_only:
        if not entry.closed_at:
            print(f"close-lane: lane {args.lane!r} is not closed; "
                  "--commit-only requires a closed row", file=sys.stderr)
            return 2
        try:
            paths = commit_paths(repo, registry, entry.contract)
            if closed_row_in_head(repo, registry, entry, registry_mod):
                contract_path = paths[1]
                blob = _commit_git(repo, dict(os.environ), "hash-object", "--",
                                   contract_path).strip()
                mode = ("100755" if (repo / contract_path).stat().st_mode & 0o111
                        else "100644")
                head_contract = _git(repo, "ls-tree", "HEAD", "--", contract_path)
                if (head_contract.returncode == 0
                        and head_contract.stdout.split()[:3] == [mode, "blob", blob]):
                    print(f"CLOSE-LANE-OK {args.lane} closed_at={entry.closed_at} "
                          "record already committed")
                    if not args.abandon:
                        _trigger_controller(repo)
                    return 0
            commit = commit_close(repo, paths, entry, registry_mod)
        except (CommitError, OSError, ValueError) as exc:
            print(f"close-lane: close recorded but commit failed: {exc}\n"
                  f"After fixing the cause, run: {recovery}", file=sys.stderr)
            return 1
        print(f"CLOSE-LANE-OK {args.lane} closed_at={entry.closed_at} commit={commit}")
        if not args.abandon:
            _trigger_controller(repo)
        return 0
    if entry.closed_at:
        print(f"close-lane: lane {args.lane!r} was already closed at "
              f"{entry.closed_at}", file=sys.stderr)
        if (registry.resolve().is_relative_to(repo)
                and not closed_row_in_head(repo, registry, entry, registry_mod)):
            print(f"Run: {recovery}", file=sys.stderr)
        return 2

    worktree = registry_mod.worktree_path(entry)
    branch = f"lane/{args.lane}"
    if args.readmit:
        # The owner's /adopt is the word for this lane: unlanded commits are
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
    if args.abandon or args.readmit:
        try:
            tabs = live_worker_tabs(repo, args.lane, herdr_cleanup_script(worktree))
        except OSError as exc:
            print(f"close-lane: {exc}", file=sys.stderr)
            return 1
        if tabs:
            print(f"close-lane: refusing abandonment of {args.lane}: "
                  "worker tabs are working: " + ", ".join(tabs), file=sys.stderr)
            return 1
    present = worktree.is_dir()
    if present:
        issues = worktree_issues(worktree, args.target, args.abandon, args.readmit)
        if issues:
            print(f"close-lane: refusing {args.lane} ── {len(issues)} reason(s):",
                  file=sys.stderr)
            for issue in issues:
                print(f"  {issue}", file=sys.stderr)
            return 1
    else:
        print(f"close-lane: no worktree at {worktree}; recording the close only")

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
        log = _git(repo, "log", "--format=%H %s", f"{args.target}..{abandoned_tip}")
        if log.returncode:
            print(f"close-lane: cannot compare against {args.target}: "
                  f"{log.stderr.strip()}", file=sys.stderr)
            return 1
        abandoned = [dict(zip(("hash", "subject"), line.split(" ", 1)))
                     for line in log.stdout.splitlines()]
        if not abandoned:
            print(f"close-lane: no commits outside {args.target}; "
                  "close this lane without --abandon", file=sys.stderr)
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

    # These refusals come before --check-only answers, so a check that passes
    # is not followed by a refusal it could have named.
    paths = None
    if not args.no_commit:
        try:
            branch_ref(repo)
            paths = commit_paths(repo, registry, entry.contract)
        except CommitError as exc:
            print(f"close-lane: {exc}", file=sys.stderr)
            return 1
    try:
        cleanup_script = herdr_cleanup_script(worktree)
    except OSError as exc:
        print(f"close-lane: {exc}", file=sys.stderr)
        return 1

    if args.check_only:
        print(f"CLOSE-LANE-OK {args.lane} (check-only, nothing written)")
        return 0

    when = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    branch_status = ""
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
        # back. git cannot tell a receipt from a stray source file, which is
        # what `worktree_issues` above just did, so --force is passed only for
        # the state that check certified: receipts present and nothing else
        # uncommitted. With no receipts, git's own refusal stays the guard.
        # A readmission's close discards uncommitted changes with the worktree.
        force = ["--force"] if args.readmit or has_receipts(worktree) else []
        removed = _git(repo, "worktree", "remove", *force, str(worktree))
        if removed.returncode != 0:
            print(f"close-lane: git worktree remove failed, and the registry is "
                  f"left open so the lane and the worktree stay in step: "
                  f"{removed.stderr.strip()}", file=sys.stderr)
            return 1
    for commit in abandoned or []:
        print(f"close-lane: abandoning {commit['hash']} {commit['subject']}",
              file=sys.stderr, flush=True)
    if args.abandon:
        try:
            branch_status = delete_lane_branch(repo, branch, args.target, abandoned_tip)
        except BranchDeleteError as exc:
            print(f"close-lane: abandonment failed; registry left open: {exc}",
                  file=sys.stderr)
            return 1
    closed = record_close(registry, args.lane, when, registry_mod, abandoned)
    runs_problem = close_herdr_runs(repo, args.lane, cleanup_script)
    # A run kept for a working worker may still be writing its transcript;
    # keep the project with it and name the retry (d-ah-20261015-144840).
    # --keep-worktree still closes the lane, so its project goes as well.
    claude_problem = close_claude_project(
        worktree, claude_retry,
        "herdr runs tied to the lane were kept" if runs_problem else "")
    for problem in (runs_problem, claude_problem):
        if problem:
            print(f"close-lane: lane closed, but {problem}", file=sys.stderr)
    # A kept Claude project is the decided outcome, reported with its own
    # retry; it does not leave the close unfinished, so integrate's
    # "rerun close_lane.py" (which refuses a closed lane) is never printed.
    if not args.abandon and present and not args.keep_worktree:
        branch_status = (delete_lane_branch(repo, branch, args.target)
                         if lane_checked_out else
                         f"branch kept: {branch} (lane branch was not checked out)")
    commit = ""
    if paths is not None:
        try:
            commit = commit_close(repo, paths, closed, registry_mod)
        except (CommitError, OSError, ValueError) as exc:
            print(f"close-lane: close recorded but commit failed: {exc}\n"
                  f"After fixing the cause, run: {recovery}", file=sys.stderr)
            return 1
    print(f"CLOSE-LANE-OK {args.lane} closed_at={when}"
          + (f" commit={commit}" if commit else "")
          + ("" if args.keep_worktree or not present else f" worktree removed: {worktree}")
          + (f" {branch_status}" if branch_status else ""))
    if not args.abandon and not args.readmit:
        _trigger_controller(repo)
    if runs_problem:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
