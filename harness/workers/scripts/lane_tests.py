from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

LIMIT_EACH_S = 600
LIMIT_ALL_S = 1800
OUTPUT_CAP = 4000
COPY = Path("_dev/explore/lane-tests")
REFERENCES = Path("_dev/explore/references")
ROOT = Path(__file__).resolve().parents[3]
GUARD = Path("harness/git-guard")
sys.path.append(str(ROOT / "scripts"))
import cpu_limit
import run_marks


def directory(main: Path, name: str) -> Path:
    return Path(main) / "_dev/explore" / name / "lane-tests"


def load(main: Path, name: str) -> tuple[list[dict], str, list[str]]:
    path = directory(main, name) / "tests.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], "", [f"{path} is missing"]
    except (OSError, ValueError) as error:
        return [], "", [f"{path} cannot be read: {error}"]
    if not isinstance(value, dict) or not isinstance(value.get("tests"), list):
        return [], "", [f'{path} holds no object with a list "tests"']
    tests, reason, problems = value["tests"], value.get("reason") or "", []
    if not tests and not (isinstance(reason, str) and reason.strip()):
        problems.append('a list with no test needs a "reason"')
    seen, total = set(), 0
    for index, test in enumerate(tests, 1):
        label = f"test {index}"
        if not isinstance(test, dict):
            problems.append(f"{label} is not an object")
            continue
        for field in ("id", "ground", "expected", "command"):
            if not isinstance(test.get(field), str) or not test[field].strip():
                problems.append(f'{label}: "{field}" is a nonempty string')
        identity = test.get("id")
        if isinstance(identity, str):
            label = f"test {identity}"
            if identity in seen:
                problems.append(f"{label}: the id is used twice")
            seen.add(identity)
        limit = test.get("limit_seconds")
        if type(limit) is not int or not 0 < limit <= LIMIT_EACH_S:
            problems.append(f'{label}: "limit_seconds" is an integer from 1 to {LIMIT_EACH_S}')
        else:
            total += limit
    if total > LIMIT_ALL_S:
        problems.append(f"the time limits add up to {total} seconds; at most {LIMIT_ALL_S}")
    return ([] if problems else tests), reason, problems


def digest(main: Path, name: str) -> str:
    root = directory(main, name)
    found = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        found.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return found.hexdigest()


def environment() -> dict:
    return {k: v for k, v in os.environ.items()
            if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "AGENT_HARNESS_GIT_GUARD")}


def earlier_spec(worktree: Path, name: str) -> bool:
    import todo_v3
    return not todo_v3.has_verification(git(worktree, "show", f"HEAD:docs/specs/{name}.md"))


def session_environment(worktree: Path) -> dict:
    own = Path(worktree).resolve() / GUARD
    guard = own if os.access(own / "git", os.X_OK) else ROOT / GUARD
    found = environment()
    found["AGENT_HARNESS_GIT_GUARD"] = "1"
    found["PATH"] = os.pathsep.join([str(guard), found.get("PATH", os.defpath)])
    requirements = Path(worktree).resolve() / "harness/requirements.txt"
    if requirements.exists():
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from harness.agent_host import environment as python_environment
        found["PATH"] = os.pathsep.join([str(python_environment.ensure(requirements).parent), found["PATH"]])
    return found


def git(worktree: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True, env=environment())
    if done.returncode:
        raise ValueError(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[-300:]}")
    return done.stdout


def dirty(worktree: Path) -> str:
    return git(worktree, "status", "--porcelain", "--", ".", ":(exclude)_dev/farm/").strip()


def merge_head(worktree: Path) -> str:
    done = subprocess.run(["git", "-C", str(worktree), "rev-parse", "--verify", "--quiet", "MERGE_HEAD"],
                          capture_output=True, text=True, env=environment())
    return "" if done.returncode else done.stdout.strip()


def unmerged(worktree: Path) -> list[str]:
    listed = git(worktree, "diff", "--name-only", "--diff-filter=U", "-z")
    return sorted(set(filter(None, listed.split("\0"))))


def restore(worktree: Path) -> None:
    git(worktree, "reset", "--quiet", "--hard", "HEAD")
    git(worktree, "clean", "--quiet", "-ffd", "-e", "_dev/farm/")


def place(source: Path, target: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.exists():
        shutil.rmtree(target)
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True)


def place_references(main: Path, name: str, worktree: Path) -> None:
    place(Path(main) / "_dev/explore" / name / "references", Path(worktree) / REFERENCES)


def end_group(process: subprocess.Popen) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            continue


def run_one(test: dict, worktree: Path, env: dict, repository: Path | None = None) -> dict:
    result = {k: test[k] for k in ("id", "ground", "expected", "command")}
    env = run_marks.mark_command(env)
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(test["command"], shell=True, cwd=worktree, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
                                   env=env)
        try:
            ended = cpu_limit.wait(process, test["limit_seconds"])
        finally:
            left_running = run_marks.end_command(env, process, lambda: end_group(process),
                                                 repository=repository or worktree, runner="lane test runner",
                                                 cwd=worktree, notify=False)
        code, why = ended.code, ""
        if ended.passed:
            why = (f"it passed {ended.passed} and was stopped, {ended.wall_seconds:.0f} seconds after it "
                   f"began, with {ended.cpu_seconds:.0f} seconds of CPU time read")
        output.seek(0, os.SEEK_END)
        output.seek(max(0, output.tell() - OUTPUT_CAP))
        text = output.read().decode("utf-8", "replace")
    left = dirty(worktree)
    if left and not why:
        why = "the worktree was not clean after it: " + left[:500]
    lines = run_marks.report_lines(left_running, left_running.named) if left_running else []
    if lines:
        text += "\nthe test left processes running:\n" + "\n".join(lines)
        why = why or "the test left processes running"
    if why:
        text += "\n" + why
    result.update(passed=code == 0 and not why, exit=code, output=text)
    return result


def run(main: Path, name: str, worktree: Path) -> list[dict]:
    tests, _, problems = load(main, name)
    if problems:
        raise ValueError(", ".join(problems))
    worktree = Path(worktree)
    restore(worktree)
    earlier = earlier_spec(worktree, name)
    place(directory(main, name), worktree / COPY)
    place_references(main, name, worktree)
    results = []
    for test in tests:
        try:
            results.append(run_one(test, worktree, environment() if earlier else session_environment(worktree),
                                   main))
        finally:
            restore(worktree)
    return results


def finding(result: dict, commit: str) -> str:
    return (f"lane test {result['id']} fails on {commit[:12]}. Ground: {result['ground']} "
            f"Expected: {result['expected']} Command: {result['command']}")


def summary(results: list[dict]) -> str:
    if not results:
        return "Lane tests: none in the list"
    lines = [f"Lane tests passed: {sum(r['passed'] for r in results)} of {len(results)}"]
    for result in results:
        if not result["passed"]:
            lines.append(f"FAILED {result['id']}\n  ground: {result['ground']}\n  expected: {result['expected']}\n"
                         f"  command: {result['command']}\n  output:\n{result['output']}")
    return "\n".join(lines)
