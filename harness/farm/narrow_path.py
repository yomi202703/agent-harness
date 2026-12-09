#!/usr/bin/env python3
"""The landing of a Spec's narrow-path items at its adoption
(docs/specs/narrow-path.md item 2).

`adopt.py check` calls `land` once its check of today finds nothing to refuse.
Each item of the Spec's `## Narrow path` names a script under the
investigation's `_dev/explore/NAME/`; the scripts run in turn on a copy of the
selected main's files, what each changed becomes one commit on the branch
`narrow/NAME`, the repository's common check judges the whole in a detached
worktree, and the branch lands through `merge_branch` of
`scripts/land_records.py`, before the adoption's worktree is made from the
selected main that now holds the items.

`land` returns when the items landed or the Spec holds none, and raises
`Refused` with the reason otherwise; `adopt.py` exits 3 on it. A failure that
raises anything else, or a step that is killed, is a failed step the
Supervisor escalates; answering runs the step again, which first removes what
the earlier run left.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _directory in (ROOT / "scripts", ROOT / "harness/workers/scripts"):
    if str(_directory) not in sys.path:
        sys.path.insert(0, str(_directory))
import investigate as I  # noqa: E402
import investigation_states as S  # noqa: E402
import land_records  # noqa: E402
import records  # noqa: E402
import repo_policy  # noqa: E402
import todo_v3 as V  # noqa: E402

# How long one item's script, and the common check, may run.
SCRIPT_SECONDS = 600
CHECK_SECONDS = 3600
# What no item's change may touch: the Specs, the contracts, and every path
# `scripts/land_records.py` lands as a record.
FORBIDDEN = ("contracts/", "docs/specs/", *land_records.RECORD_PREFIXES)
# What a step's git leaves out of its environment: the mark of the git guard,
# and what would point its git at another repository than the one it names.
GIT_UNSET = ("AGENT_HARNESS_GIT_GUARD", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


class Refused(ValueError):
    """The adoption is refused for its narrow-path items."""


def branch_of(name: str) -> str:
    return f"narrow/{name}"


def place(root: Path, name: str) -> Path:
    """The step's directories, fixed by the repository and the investigation's
    name: beside the main checkout, as an adoption's worktree is, and so outside
    every git repository where the main checkout's parent is."""
    digest = hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:12]
    return root.parent / f".narrow-{root.name}-{digest}-{name}"


def step_env() -> dict:
    return {key: value for key, value in os.environ.items() if key not in GIT_UNSET}


def script_env(home: Path) -> dict:
    """What a script runs in: PATH, LANG and the LC_ variables as the step has
    them, and HOME naming a directory of the step's own."""
    env = {key: value for key, value in os.environ.items()
           if key in ("PATH", "LANG") or key.startswith("LC_")}
    env["HOME"] = str(home)
    return env


def git(cwd: Path, *args: str, env=None, input: str | None = None) -> str:
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                          env=env or step_env(), input=input,
                          stdin=None if input is not None else subprocess.DEVNULL)
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[-500:]}")
    return done.stdout


def run_group(argv, *, cwd: Path, env: dict, seconds: float, log: Path, shell: bool = False):
    """Run ARGV in a process group of its own with its output in LOG; the whole
    group is stopped when the leader ends or its time runs out. Returns the exit
    status, or None when the time ran out."""
    with log.open("wb") as out:
        process = subprocess.Popen(argv, cwd=cwd, env=env, shell=shell, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            code = None
        except BaseException:
            V.end_group(process, V.KILL_GRACE_S)
            raise
        V.end_group(process, V.KILL_GRACE_S)
    return code


def tail(log: Path, size: int = 1500) -> str:
    try:
        return log.read_bytes()[-size:].decode("utf-8", errors="replace").strip()
    except OSError:
        return ""


def snapshot(top: Path) -> dict:
    """Every file and symbolic link under TOP by its path: what git would see of it."""
    found = {}
    for directory, dirs, files in os.walk(top):
        for entry in [*dirs, *files]:
            path = Path(directory) / entry
            relative = path.relative_to(top).as_posix()
            if path.is_symlink():
                found[relative] = ("link", os.readlink(path))
            elif entry in files and path.is_file():
                mode = path.stat().st_mode & 0o111
                found[relative] = ("file", bool(mode), hashlib.sha256(path.read_bytes()).hexdigest())
    return found


def place_path(source: Path, target: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        os.symlink(os.readlink(source), target)
    else:
        shutil.copyfile(source, target)
        os.chmod(target, source.stat().st_mode & 0o777)


def linked_part(tree: Path, path: str, changed) -> str | None:
    """The leading part of PATH that is a symbolic link in TREE and not one of
    the CHANGED paths an item's change replaces, PATH itself left out, or None
    when no part of it is one."""
    parts = Path(path).parts
    for end in range(1, len(parts)):
        part = "/".join(parts[:end])
        if part not in changed and tree.joinpath(*parts[:end]).is_symlink():
            return part
    return None


def remove_path(target: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)


def literal(env: dict) -> dict:
    """ENV with pathspecs read as literal paths."""
    return {**env, "GIT_LITERAL_PATHSPECS": "1"}


def registered(root: Path, tree: Path) -> bool:
    listing = git(root, "worktree", "list", "--porcelain")
    resolved = str(tree.resolve()) if tree.exists() else str(tree)
    return any(line[len("worktree "):] in (str(tree), resolved)
               for line in listing.splitlines() if line.startswith("worktree "))


def remove_directories(root: Path, base: Path) -> None:
    """Remove the step's directories and the registration of its worktree."""
    tree = base / "tree"
    if registered(root, tree):
        subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", "--force", str(tree)],
                       capture_output=True, env=step_env(), stdin=subprocess.DEVNULL)
    if base.exists() or base.is_symlink():
        if base.is_symlink() or not base.is_dir():
            base.unlink()
        else:
            shutil.rmtree(base)
    git(root, "worktree", "prune")


def local_branch(root: Path, branch: str) -> bool:
    return not subprocess.run(["git", "-C", str(root), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
                              env=step_env(), stdin=subprocess.DEVNULL).returncode


def standing(root: Path, config: dict, branch: str) -> tuple[bool, str]:
    """(whether the step's branch stands, its PR's url or the empty string):
    on the remote, or on the local service as the source of an open PR. It
    also stands, for T3, when the service, or the local service's PR record,
    has a merged PR from it into the main branch whose head the selected main
    holds, which is named as an open one is (docs/specs/landing-guard.md
    item 11): a merged step branch is deleted from the remote."""
    integrate = land_records._integrate()
    host = integrate.hosting(root, config)
    if config["service"] == "local":
        prs = host.open_prs(branch)
        if prs:
            return True, prs[0]["url"]
    else:
        remote = git(root, "ls-remote", "--heads", config["remote"], f"refs/heads/{branch}").strip()
        if remote:
            prs = host.open_prs(branch)
            return True, (prs[0]["url"] if prs else "")
    landed = [pr for pr in host.merged_prs(branch) if pr["destination_branch"] == config["main_branch"]]
    if not landed:
        return False, ""
    main = integrate.fetch_main(root, config)
    for pr in landed:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "-q",
                               f"{pr.get('source_commit') or ''}^{{commit}}"], capture_output=True, text=True,
                              env=step_env(), stdin=subprocess.DEVNULL).stdout.strip()
        if pr.get("source_commit") and head and integrate.is_landed(root, main, head):
            return True, pr["url"]
    return False, ""


def items_of(root: Path, name: str, status: dict) -> list[dict]:
    text = S.prepared_text(root, name, status).decode("utf-8")
    try:
        return V.narrow_path(text)
    except V.V3Error as exc:
        raise Refused(f"the Spec's ## Narrow path breaks its form: {exc}") from exc


def script_of(root: Path, name: str, item: dict) -> Path:
    """The item's script, once symbolic links are resolved: a regular file under
    the investigation's directory."""
    directory = I.run_path(root, name).resolve()
    given = item["script"].strip()
    path = (root / given).resolve()
    if not given or Path(given).is_absolute() or not path.is_relative_to(directory) or not path.is_file():
        raise Refused(f"item {item['id']}: `script` {given!r} names no regular file under "
                      f"_dev/explore/{name}/ once symbolic links are resolved")
    return path


def idea_row_ended(root: Path, status: dict) -> str | None:
    """Why the investigation's idea row has ended, or None while it is an idea row."""
    idea_row = status["idea_row"]
    rows = records.current_rows(root)
    row = next((r for r in rows if r["id"] == idea_row), {})
    if row.get("status") == V.IDEA:
        return None
    if row.get("status") == "dropped" and row.get("spec") is None:
        return V.not_idea(rows, idea_row)
    return f"{idea_row} has ended: {row.get('status', 'not a row of the main checkout')}"


def pr_body(name: str, items: list[dict], command: str) -> str:
    listed = ", ".join(item["id"] for item in items)
    return (f"## What\n\nThe narrow-path items of investigation `{name}` ({listed}), landed by the "
            "Supervisor at the adoption of its Spec, before its lane opens (docs/specs/narrow-path.md "
            "item 2). Each commit is one item, holding its `change` and `reason`.\n\n"
            f"## Check\n\nThe common check `{command}` ran in a detached worktree at the selected main "
            "holding every item's change, and passed (exit status 0).\n\n"
            "## Left out\n")


def land(root: Path, name: str, status: dict) -> dict | None:
    """Land the narrow-path items of investigation NAME's Spec; None when it holds none."""
    items = items_of(root, name, status)
    if not items:
        return None  # T2
    for key in GIT_UNSET:
        os.environ.pop(key, None)
    branch, base = branch_of(name), place(root, name)
    config = None
    # `owned`: the step's branch is its own from here, as no branch stands;
    # `left`: the branch has left the step.
    owned, left = [], []
    try:
        config = repo_policy.settings(root, required=True)
        # What an earlier run left.
        remove_directories(root, base)
        stands, url = standing(root, config, branch)
        if stands:  # T3
            raise Refused(f"the branch {branch} of its narrow-path items stands"
                          + (f", with its PR {url}" if url else ""))
        owned.append(True)
        if local_branch(root, branch):
            git(root, "branch", "-D", "--quiet", branch)
        return run_landing(root, name, status, config, items, branch, base, land_records._integrate(), left)
    except Refused as exc:
        if left:
            raise Refused(f"{exc}, and the branch {branch} left the step" + pr_named(root, config, branch)) from exc
        if owned:
            drop_branch(root, branch)
        raise
    except (Exception, SystemExit) as exc:
        detail = str(getattr(exc, "stderr", None) or exc or type(exc).__name__).strip()[-600:]
        if left:  # T5
            raise Refused(f"landing the narrow-path items failed after the branch {branch} left the step"
                          + pr_named(root, config, branch) + f": {detail}") from exc
        if owned:
            drop_branch(root, branch)  # T4
        raise Refused(f"landing the narrow-path items failed before its branch {branch} left the step: "
                      f"{detail}") from exc
    finally:
        try:
            remove_directories(root, base)
        except (Exception, SystemExit) as exc:
            print(f"narrow path: the step's directories at {base} were not removed: {exc}", file=sys.stderr)


def pr_named(root: Path, config: dict, branch: str) -> str:
    try:
        _, url = standing(root, config, branch)
    except Exception:
        return ""
    return f", its PR {url}" if url else ", with no open PR"


def drop_branch(root: Path, branch: str) -> None:
    if local_branch(root, branch):
        subprocess.run(["git", "-C", str(root), "branch", "-D", "--quiet", branch], capture_output=True,
                       env=step_env(), stdin=subprocess.DEVNULL)


def run_landing(root, name, status, config, items, branch, base, integrate, left) -> dict:
    main = integrate.fetch_main(root, config)  # The selected main, read once.
    scripts = [(item, script_of(root, name, item)) for item in items]
    copy, home, tree = base / "copy", base / "home", base / "tree"
    for directory in (copy, home):
        directory.mkdir(parents=True)
    index = base / "index"
    env = step_env()
    git(root, "read-tree", main, env={**env, "GIT_INDEX_FILE": str(index)})
    git(root, "checkout-index", "-a", f"--prefix={copy}/", env={**env, "GIT_INDEX_FILE": str(index)})
    index.unlink()
    for_script = script_env(home)
    found = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=copy, env=for_script, capture_output=True,
                           stdin=subprocess.DEVNULL)
    if found.returncode == 0:
        raise Refused(f"the step's directory {copy} lies inside a git repository")
    git(root, "worktree", "add", "--quiet", "--detach", str(tree), main)
    import _worktree
    _worktree.link_untracked(records.main_checkout(root), tree)
    for item, script in scripts:
        before = snapshot(copy)
        log = base / f"{item['id']}.log"
        code = run_group(["python3", str(script)], cwd=copy, env=for_script,
                         seconds=SCRIPT_SECONDS, log=log)
        if code is None:
            raise Refused(f"item {item['id']}: its script ran past {SCRIPT_SECONDS} seconds and was stopped")
        if code:
            raise Refused(f"item {item['id']}: its script exited {code}: {tail(log)}")
        after = snapshot(copy)
        changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path)
                         and ".git" not in Path(path).parts)
        # Whether git ignores an added path is judged before anything is placed
        # in the worktree, where a path below a link `link_untracked` made would
        # be written through it into the main checkout; git judges such a path
        # by the link, which it cannot look beyond.
        probe = {path: linked_part(tree, path, changed) or path for path in changed if path not in before}
        ignored_probes = set()
        if probe:
            done = subprocess.run(["git", "-C", str(tree), "check-ignore", "--stdin", "-z"],
                                  input="\0".join(dict.fromkeys(probe.values())) + "\0",
                                  capture_output=True, text=True, env=env)
            if done.returncode not in (0, 1):
                raise RuntimeError(f"git check-ignore exited {done.returncode}: {done.stderr.strip()[-500:]}")
            ignored_probes = {path for path in done.stdout.split("\0") if path}
        change = [path for path in changed if probe.get(path) not in ignored_probes]
        if not change:
            raise Refused(f"item {item['id']}: its script left no change")
        beyond = [path for path in change if linked_part(tree, path, changed)]
        if beyond:
            raise Refused(f"item {item['id']}: its change adds {', '.join(beyond)} beyond a symbolic link of "
                          "the worktree, which git does not take")
        for path in change:
            if path in after:
                place_path(copy / path, tree / path)
            else:
                remove_path(tree / path)
        touched = [path for path in change if path.startswith(FORBIDDEN)]
        if touched:
            raise Refused(f"item {item['id']}: its change touches {', '.join(touched)}, under "
                          f"{', '.join(dict.fromkeys(FORBIDDEN))}, which no narrow-path item changes")
        git(tree, "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
            input="\0".join(change) + "\0", env=literal(env))
        git(tree, "commit", "--quiet", "-m", f"Narrow path {item['id']} of investigation {name}",
            "-m", f"change: {item['change']}\n\nreason: {item['reason']}")
    head = git(tree, "rev-parse", "HEAD").strip()
    command = V.check_command(tree)
    log = base / "check.log"
    code = run_group(command, cwd=tree, env=env, seconds=CHECK_SECONDS, log=log, shell=True)
    if code is None:
        raise Refused(f"the common check `{command}` ran past {CHECK_SECONDS} seconds and was stopped")
    if code:
        raise Refused(f"the common check `{command}` failed on the items' change (exit status {code}): "
                      f"{tail(log)}")
    if git(tree, "rev-parse", "HEAD").strip() != head:
        raise Refused(f"the common check `{command}` moved the worktree's HEAD")
    git(root, "branch", branch, head)

    def before_leaving():
        why = idea_row_ended(root, status)
        if why:
            raise Refused(f"the idea row has ended: {why}")

    title = f"Land the narrow-path items of investigation {name}"
    pr = land_records.merge_branch(root, config, branch, head, title, pr_body(name, items, command),
                                   before_leaving=before_leaving, left=lambda: left.append(True))
    # After the merge nothing is a refusal (docs/specs/narrow-path.md, Non-goals):
    # what keeps local main from following is reported as a record's landing reports it.
    try:
        problems = integrate.follow_remote(records.main_checkout(root), config)
    except Exception as exc:
        problems = [f"following main failed: {exc}"]
    for problem in problems:
        print(f"narrow path: local main: {problem}", file=sys.stderr)
    return dict(landed=True, number=pr["number"], url=pr["url"], items=[item["id"] for item in items])
