#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import tomllib


FORCE_ENV = "HARNESS_VERIFY_FORCE"
NESTED_ENV = "HARNESS_VERIFY_NESTED"
VOLATILE_ENV = {"_", "SHLVL", "PWD", "OLDPWD", FORCE_ENV, NESTED_ENV}
SESSION_ENV = re.compile(
    r"(?:^|_)(?:PANE|PANE_ID|TAB_ID|WORKSPACE_ID|SESSION_ID|SESSIONID|SESSION_KEY"
    r"|SESSION_ATTENDED|CHILD_SESSION|PID|INSTANCE_ID|AUTH_SOCK|MESSAGING_SOCKET|MESSAGING_TOKEN)$"
    r"|^(?:WEZTERM_|ITERM_|TMUX|STARSHIP_|TERM_PROGRAM|TERM_SESSION_ID$|COLORTERM$"
    r"|XPC_SERVICE_NAME$|__CFBundleIdentifier$|LaunchInstanceID$)")
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
SCRIPT_SUFFIXES = {".py", ".sh", ".bash", ".pl", ".rb", ".js", ".mjs"}
GIT_READ = {"HEAD", "config", "hooks", "info", "shallow", "modules", "commondir"}
REUSE_WINDOW_S = 86400
LIVE_PATTERN = (r"CHATGPT_APP_E2E[}'\"\]]*\s*=\s*['\"]?(?!0(?![\w.]))[^\s;'\"]"
                r"|test_\w*e2e\w*\.py|smoke_live\.py|(?<![\w.-])check\.py$")


def git(cwd: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout.rstrip(b"\n")


def shell_script(args: list[str]) -> str | None:
    command = False
    index = 0
    while index < len(args) and args[index][:1] in {"-", "+"} and args[index] not in {"-", "--"}:
        arg = args[index]
        if arg.startswith("--"):
            index += 2 if arg in {"--rcfile", "--init-file"} else 1
            continue
        command = command or "c" in arg[1:]
        index += 2 if arg[1:].endswith("o") or arg[1:].endswith("O") else 1
    if index < len(args) and args[index] == "--":
        index += 1
    return args[index] if command and index < len(args) else None


def tokens(argv: list[str]) -> list[str]:
    words = list(argv)
    for index, arg in enumerate(argv[:-1]):
        if Path(arg).name in {"sh", "bash", "zsh", "dash", "ksh"}:
            script = shell_script(argv[index + 1:])
            if script is None:
                continue
            try:
                words.extend(shlex.split(script))
            except ValueError:
                pass
    return words


def live_command(argv: list[str]) -> bool:
    words = tokens(argv)
    nested_live = "--live" in words and any(Path(w).name in {"run.sh", "receipt_run.py"} for w in words)
    return (os.environ.get("CHATGPT_APP_E2E", "0") not in {"", "0"} or nested_live
            or any(re.search(LIVE_PATTERN, w) for w in words))


def dispatched_row(argv: list[str]) -> str | None:
    words = tokens(argv)
    if not any(Path(w).name == "todo_v3.py" for w in words) or "acceptance" not in words:
        return None
    index = words.index("--row") if "--row" in words else -1
    return words[index + 1] if 0 <= index < len(words) - 1 else ""


def row_declared_live(root: Path, row: str) -> bool:
    scripts = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import records
    roots = [root]
    try:
        listed = os.fsdecode(git(root, "worktree", "list", "--porcelain"))
        roots.append(Path(listed.splitlines()[0].removeprefix("worktree ")))
    except (OSError, ValueError, IndexError):
        pass
    paths = set()
    for base in roots:
        paths.update(records.files(base, records.CONTRACTS, "*.toml"))
        for record in records.files(base, records.LANES_OPENED):
            try:
                entry = json.loads(record.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(entry, dict) and isinstance(entry.get("contract"), str):
                paths.add(records.locate(base, entry["contract"]))
    for path in sorted(paths):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("row_id") == row and any(
                isinstance(item, dict) and item.get("live") is True
                for item in data.get("acceptance", [])):
            return True
    return False


def shebang(path: Path, search_path: str) -> Path | None:
    try:
        with path.open("rb") as stream:
            head = stream.read(4096)
    except OSError:
        return None
    if not head.startswith(b"#!"):
        return None
    lines = os.fsdecode(head[2:]).splitlines()
    words = lines[0].split() if lines else []
    if words and Path(words[0]).name == "env":
        words = [w for w in words[1:] if not w.startswith("-") and "=" not in w]
    if words and Path(words[0]).name in {"sh", "bash"} and len(lines) > 1:
        match = re.match(r"""'''exec' "?([^"]+)"? """, lines[1])
        if match:
            words = [match.group(1)]
    if not words:
        return None
    found = shutil.which(words[0], path=search_path)
    return Path(found).absolute() if found else None


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def head_tree(cwd: Path) -> str:
    try:
        return os.fsdecode(git(cwd, "rev-parse", "HEAD^{tree}"))
    except (OSError, ValueError):
        return ""


def fingerprint(cwd: Path, root: Path, common: Path, argv: list[str],
                out: Path | None) -> str:
    tree = os.fsdecode(git(cwd, "rev-parse", "HEAD^{tree}"))
    git_dir = Path(os.fsdecode(git(cwd, "rev-parse", "--absolute-git-dir"))).resolve()
    digest = hashlib.sha256()

    def field(value):
        data = json.dumps(value, sort_keys=True, ensure_ascii=True).encode()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    def label(path: Path) -> str:
        if git_dir != common and path.absolute().is_relative_to(git_dir):
            return "gitdir:/" + path.absolute().relative_to(git_dir).as_posix()
        if path.absolute().is_relative_to(common):
            return "git:/" + path.absolute().relative_to(common).as_posix()
        try:
            return "@/" + path.absolute().relative_to(root).as_posix()
        except ValueError:
            return str(path.absolute())

    def file(path: Path, content: bool, ancestors=frozenset()):
        if out is not None and path.absolute() == out.absolute():
            return
        field(label(path))
        if not path.exists() and not path.is_symlink():
            field("absent")
            return
        info = path.lstat()
        field(stat.S_IMODE(info.st_mode))
        if path.is_symlink():
            field(os.readlink(path))
            try:
                target = path.resolve()
            except (OSError, RuntimeError):
                return
            if target not in ancestors:
                file(target, content, ancestors | {path})
        elif path.is_dir():
            real = path.resolve()
            if real in ancestors:
                return
            for child in sorted(path.iterdir()):
                if child.name not in SKIP_DIRS and child.suffix not in {".pyc", ".pyo"}:
                    file(child, content, ancestors | {real})
        elif path.is_file() and content:
            with path.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            field(info.st_size)
        else:
            field([stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns])

    env = {k: "set" if SESSION_ENV.search(k) else v.replace(str(root), "@")
           for k, v in os.environ.items() if k not in VOLATILE_ENV}
    field(["receipt-v2", label(cwd), tree, argv, env])
    file(Path(__file__).resolve(), True)
    field([os.fsdecode(git(cwd, *args)) for args in (
        ("rev-parse", "--symbolic-full-name", "HEAD"), ("rev-parse", "HEAD"),
        ("ls-files", "-s", "-z"), ("for-each-ref", "--format=%(refname) %(objectname)"))])
    for name in sorted(GIT_READ):
        file(common / name, False)
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    for name in sorted(set(names) - {b""}):
        rel = Path(os.fsdecode(name))
        if rel.parts[:2] == ("_dev", "farm"):
            continue
        file(root / rel, True)
    ignored = git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    for name in sorted(set(ignored.split(b"\0")) - {b""}):
        rel = Path(os.fsdecode(name))
        if (rel.parts[:2] in {("_dev", "farm"), ("_dev", "explore")}
                or SKIP_DIRS.intersection(rel.parts) or rel.suffix in {".pyc", ".pyo"}
                or (root / rel / ".git").exists()):
            continue
        file(root / rel, rel.name == ".env")
    executables = {Path(sys.executable).absolute()}
    search_path = os.pathsep.join(str(Path(p) if Path(p).is_absolute() else cwd / p)
                                  for p in os.get_exec_path())
    runtime_dirs = set()
    for word in tokens(argv):
        candidate = str(cwd / word) if os.sep in word and not Path(word).is_absolute() else word
        executable = shutil.which(candidate, path=search_path)
        if executable:
            path = Path(executable)
            if not path.is_absolute():
                path = cwd / path
            executables.add(path.absolute())
        elif (os.sep in word and Path(candidate).suffix in SCRIPT_SUFFIXES
              and Path(candidate).is_file()):
            executables.add(Path(candidate).absolute())
    pending = list(executables)
    while pending:
        interpreter = shebang(pending.pop(), search_path)
        if interpreter is not None and interpreter not in executables:
            executables.add(interpreter)
            pending.append(interpreter)
    for executable in executables:
        if executable.suffix == ".py" and not executable.is_relative_to(root):
            runtime_dirs.add(str(executable.parent))
    for executable in sorted(executables):
        file(executable, executable.is_relative_to(root))
        if re.fullmatch(r"python[0-9.]*", executable.name):
            found = subprocess.run([str(executable), "-c",
                "import json,os,sys; print(json.dumps([os.path.abspath(p) for p in sys.path if p and os.path.abspath(p) != os.getcwd()]))"],
                check=True, capture_output=True, text=True, cwd=cwd)
            runtime_dirs.update(json.loads(found.stdout))
    runtime_dirs = {Path(p) for p in runtime_dirs}
    for directory in sorted(p for p in runtime_dirs if not any(q in p.parents for q in runtime_dirs)):
        file(directory, directory.absolute().is_relative_to(root))
    for directory in dict.fromkeys(Path(p) for p in search_path.split(os.pathsep)):
        if directory.is_dir() and not directory.absolute().is_relative_to(root):
            for entry in sorted(directory.iterdir()):
                try:
                    info = entry.stat()
                except OSError:
                    continue
                field([str(entry), info.st_size, info.st_mtime_ns])
    origins = git(cwd, "config", "--list", "--show-origin", "-z").split(b"\0")
    for origin in sorted({o for o in origins if o.startswith(b"file:")}):
        path = Path(os.fsdecode(origin[5:]))
        path = path if path.is_absolute() else cwd / path
        if not path.absolute().is_relative_to(common) or (
                git_dir != common and path.absolute().is_relative_to(git_dir)):
            file(path, False)
    try:
        hooks = Path(os.fsdecode(git(cwd, "config", "--path", "core.hooksPath")))
    except ValueError:
        hooks = None
    if hooks is not None:
        hooks = hooks if hooks.is_absolute() else root / hooks
        file(hooks, hooks.is_relative_to(root))
    return digest.hexdigest()


def read_receipt(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_receipt(path: Path, receipt: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=path.name + ".", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(receipt, stream, sort_keys=True)
        stream.write("\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def prune(directory: Path) -> None:
    limit = time.time() - REUSE_WINDOW_S
    for path in directory.glob("*.json*"):
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
        except OSError:
            pass


def checkout(cwd: Path) -> tuple[Path, Path] | None:
    try:
        root = Path(os.fsdecode(git(cwd, "rev-parse", "--show-toplevel"))).resolve()
        common = Path(os.fsdecode(git(cwd, "rev-parse", "--git-common-dir")))
    except (OSError, ValueError) as exc:
        print(f"run.sh: reuse unavailable: {exc}", file=sys.stderr)
        return None
    return root, (common if common.is_absolute() else cwd / common).resolve()


def run(argv: list[str], *, cwd: Path, out: Path | None = None,
        force: bool = False, live: bool = False) -> dict:
    cwd = cwd.resolve()
    if out is not None and not out.is_absolute():
        out = cwd / out
    found = checkout(cwd)
    root, common = found if found else (cwd, None)
    forced = os.environ.get(FORCE_ENV)
    force = force or (forced is not None and forced != "" and Path(forced).resolve() == root)
    row = dispatched_row(argv)
    live = live or live_command(argv) or (row is not None and row_declared_live(root, row))
    reusable = not live and not force and row is None
    started = now()
    clock = time.monotonic()
    key = ""
    tree = head_tree(cwd)
    if common is not None:
        try:
            key = fingerprint(cwd, root, common, argv, out)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"run.sh: reuse unavailable: {exc}", file=sys.stderr)
    cache = common / "verify-cache" / f"{key}.json" if key and common else None
    if reusable and cache is not None:
        previous = read_receipt(cache)
        recorded = previous.get("recorded_at", 0)
        if (previous.get("fingerprint") == key and previous.get("argv") == argv
                and previous.get("exit") == 0 and previous.get("reusable") is True
                and isinstance(recorded, (int, float))
                and 0 <= time.time() - recorded < REUSE_WINDOW_S):
            receipt = {**previous, "cwd": str(cwd), "reused": True,
                       "reuse_checked_at": started}
            if out is not None:
                write_receipt(out, receipt)
            print(f"run.sh: reused {key}", file=sys.stderr)
            return receipt
    env = dict(os.environ)
    if force or live:
        env[FORCE_ENV] = str(root)
    env.pop(NESTED_ENV, None)
    if row is not None and not live:
        env[NESTED_ENV] = str(root)
    try:
        code = subprocess.run(["bash", "-c", '"$@"; exit $?', "run.sh", *argv],
                              cwd=cwd, env=env).returncode
    except OSError as exc:
        print(f"run.sh: {exc}", file=sys.stderr)
        code = 127
    if code < 0:
        code = 128 - code
    if key and reusable and code == 0:
        try:
            reusable = fingerprint(cwd, root, common, argv, out) == key
        except (OSError, ValueError, subprocess.SubprocessError):
            reusable = False
    receipt = {"argv": argv, "exit": code, "started_at": started,
               "finished_at": now(),
               "cwd": str(cwd), "tree": tree, "fingerprint": key,
               "reusable": reusable, "reused": False, "live": live,
               "recorded_at": time.time(), "duration_s": time.monotonic() - clock}
    if out is not None:
        write_receipt(out, receipt)
    if cache is not None and reusable and code == 0:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            write_receipt(cache, receipt)
        except OSError as exc:
            print(f"run.sh: receipt not cached: {exc}", file=sys.stderr)
        prune(cache.parent)
    return receipt


USAGE = ("run.sh: usage: run.sh --out <receipt.json> [--force] [--live] "
         "-- <command> [args...]")


def main(args: list[str]) -> int:
    out, force, live = "", False, False
    while args and args[0] != "--":
        option = args.pop(0)
        if option == "--out":
            out = args.pop(0) if args else ""
        elif option == "--force":
            force = True
        elif option == "--live":
            live = True
        else:
            print(f"run.sh: unexpected argument: {option}", file=sys.stderr)
            return 2
    command = args[1:]
    if not out or not command:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        receipt = run(command, cwd=Path.cwd(), out=Path(out), force=force,
                      live=live)
    except OSError as exc:
        print(f"run.sh: could not write receipt: {exc}", file=sys.stderr)
        return 1
    return receipt["exit"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
