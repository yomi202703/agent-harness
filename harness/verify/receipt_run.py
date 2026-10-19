#!/usr/bin/env python3
"""Run acceptance, reusing only a successful, unchanged local receipt.

The fingerprint covers checkout bytes (including tests and dependency locks),
installed Python runtimes/packages, local dependency directories, executables,
argv, cwd and environment. External services/state must use --live; explicit
--input paths extend the file dependency boundary. Landing uses --force and
exports that choice to nested runners. Receipt values never contain env secrets.
"""
from __future__ import annotations

import argparse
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
import time


VOLATILE_ENV = {"_", "SHLVL", "HARNESS_VERIFY_FORCE"}
DEPENDENCY_DIRS = {".venv", "venv", "node_modules"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
# An assignment enabling the real-app e2e in any language (`X=1`, perl's
# `$ENV{X}=1`, `environ["X"]="1"`), or a named e2e/live test file.
LIVE_PATTERN = (r"CHATGPT_APP_E2E[}'\"\]]*\s*=\s*['\"]?(?!0(?![\w.]))[^\s;'\"]"
                r"|test_\w*e2e\w*\.py|smoke_live\.py")


def git(cwd: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout.rstrip(b"\n")


def tokens(argv: list[str]) -> list[str]:
    words = list(argv)
    for index, arg in enumerate(argv[:-1]):
        if arg == "-c" and index and Path(argv[index - 1]).name in {"sh", "bash", "zsh"}:
            try:
                words.extend(shlex.split(argv[index + 1]))
            except ValueError:
                pass  # Shell syntax errors are still executed and reported.
    return words


def live_command(argv: list[str]) -> bool:
    words = tokens(argv)
    return (os.environ.get("CHATGPT_APP_E2E", "0") not in {"", "0"}
            or any(re.search(LIVE_PATTERN, w) for w in words))


def dispatcher(argv: list[str]) -> bool:
    # The v3 adapter validates the Spec, then calls run_in_group with the real
    # command. Always enter it: an outer cache cannot know whether that command
    # is live. The inner runner owns reuse of the actual acceptance.
    words = tokens(argv)
    return any(Path(w).name == "todo_v3.py" for w in words) and "acceptance" in words


def fingerprint(cwd: Path, argv: list[str], out: Path | None,
                inputs: list[Path]) -> tuple[str, str, Path]:
    root = Path(os.fsdecode(git(cwd, "rev-parse", "--show-toplevel")))
    common = Path(os.fsdecode(git(cwd, "rev-parse", "--git-common-dir")))
    if not common.is_absolute():
        common = cwd / common
    tree = os.fsdecode(git(cwd, "rev-parse", "HEAD^{tree}"))
    digest = hashlib.sha256()

    def field(value):
        data = json.dumps(value, sort_keys=True, ensure_ascii=True).encode()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)

    def file(path: Path, ancestors=frozenset()):
        if out is not None and path.absolute() == out.absolute():
            return
        field(str(path))
        if not path.exists() and not path.is_symlink():
            field("absent")
            return
        info = path.lstat()
        field(stat.S_IMODE(info.st_mode))
        if path.is_symlink():
            field(os.readlink(path))
            target = path.resolve()
            if target not in ancestors:
                file(target, ancestors | {path})
        elif path.is_dir():
            real = path.resolve()
            if real in ancestors:
                return
            for child in sorted(path.iterdir()):
                if child.name not in SKIP_DIRS and child.suffix not in {".pyc", ".pyo"}:
                    file(child, ancestors | {real})
        elif path.is_file():
            with path.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            field(info.st_size)
        else:
            raise ValueError(f"cannot fingerprint special file {path}")

    field(["receipt-v1", str(cwd), tree, argv,
           {k: v for k, v in os.environ.items() if k not in VOLATILE_ENV}])
    file(Path(__file__).resolve())
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    for name in sorted(set(names) - {b""}):
        rel = Path(os.fsdecode(name))
        if rel.parts[:3] == ("_dev", "farm", "receipts"):
            continue
        file(root / rel)
    ignored = git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    for name in sorted(set(ignored.split(b"\0")) - {b""}):
        rel = Path(os.fsdecode(name))
        if DEPENDENCY_DIRS.intersection(rel.parts) or rel.name == ".env":
            file(root / rel)
    executables = {Path(sys.executable).absolute()}
    search_path = os.pathsep.join(str(Path(p) if Path(p).is_absolute() else cwd / p)
                                  for p in os.get_exec_path())
    for word in tokens(argv):
        candidate = str(cwd / word) if os.sep in word and not Path(word).is_absolute() else word
        executable = shutil.which(candidate, path=search_path)
        if executable:
            path = Path(executable)
            if not path.is_absolute():
                path = cwd / path
            executables.add(path.absolute())
    runtime_dirs = set()
    for executable in sorted(executables):
        file(executable)
        if re.fullmatch(r"python[0-9.]*", executable.name):
            found = subprocess.run([str(executable), "-c",
                "import json,os,sys; print(json.dumps([os.path.abspath(p) for p in sys.path if p and os.path.abspath(p) != os.getcwd()]))"],
                check=True, capture_output=True, text=True, cwd=cwd)
            runtime_dirs.update(json.loads(found.stdout))
    runtime_dirs = {Path(p) for p in runtime_dirs}
    for directory in sorted(p for p in runtime_dirs if not any(q in p.parents for q in runtime_dirs)):
        file(Path(directory))
    for path in inputs:
        file(path if path.is_absolute() else cwd / path)
    return digest.hexdigest(), tree, common.resolve()


def read_receipt(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_receipt(path: Path, receipt: dict) -> None:
    # Unique temporary names let concurrent readers see only complete JSON.
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=path.name + ".", delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(receipt, stream, sort_keys=True)
        stream.write("\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def run(argv: list[str], *, cwd: Path, out: Path | None = None,
        force: bool = False, live: bool = False, inputs: list[Path] = ()) -> dict:
    cwd = cwd.resolve()
    if out is not None and not out.is_absolute():
        out = cwd / out
    force = force or os.environ.get("HARNESS_VERIFY_FORCE") == "1"
    live = live or live_command(argv)
    reusable = not live and not dispatcher(argv)
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    clock = time.monotonic()
    try:
        key, tree, common = fingerprint(cwd, argv, out, inputs)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"run.sh: reuse unavailable: {exc}", file=sys.stderr)
        key, tree, common = "", "", None
    cache = common / "verify-cache" / f"{key}.json" if key and common else None
    if reusable and not force and cache is not None:
        previous = read_receipt(cache)
        recorded = previous.get("recorded_at", 0)
        if (previous.get("fingerprint") == key and previous.get("argv") == argv
                and previous.get("exit") == 0 and previous.get("reusable") is True
                and isinstance(recorded, (int, float))
                and 0 <= time.time() - recorded < 86400):
            receipt = {**previous, "reused": True, "reuse_checked_at": started}
            if out is not None:
                write_receipt(out, receipt)
            print(f"run.sh: reused {key}", file=sys.stderr)
            return receipt
    env = dict(os.environ)
    if force or live:
        env["HARNESS_VERIFY_FORCE"] = "1"
    try:
        code = subprocess.run(argv, cwd=cwd, env=env).returncode
    except OSError as exc:
        print(f"run.sh: {exc}", file=sys.stderr)
        code = 127
    # Tests may create/change inputs. Such a run is recorded but cannot certify
    # the starting fingerprint for reuse.
    if key and reusable:
        try:
            after, _, _ = fingerprint(cwd, argv, out, inputs)
            reusable = after == key
        except (OSError, ValueError, subprocess.SubprocessError):
            reusable = False
    receipt = {"argv": argv, "exit": code, "started_at": started,
               "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "cwd": str(cwd), "tree": tree, "fingerprint": key,
               "reusable": reusable, "reused": False, "live": live,
               "recorded_at": time.time(), "duration_s": time.monotonic() - clock}
    if out is not None:
        write_receipt(out, receipt)
    if cache is not None and reusable and code == 0:
        cache.parent.mkdir(parents=True, exist_ok=True)
        write_receipt(cache, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--force", action="store_true", help="run even with a matching receipt (landing)")
    parser.add_argument("--live", action="store_true", help="always run entries that read outside state")
    parser.add_argument("--input", action="append", default=[], type=Path,
                        help="additional external file/directory dependency")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("a command is required after --")
    try:
        receipt = run(command, cwd=Path.cwd(), out=args.out, force=args.force,
                      live=args.live, inputs=args.input)
    except OSError as exc:
        print(f"run.sh: could not write receipt: {exc}", file=sys.stderr)
        return 1
    code = receipt["exit"]
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
