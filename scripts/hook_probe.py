#!/usr/bin/env python3
"""Observe a real commit under the working hook in an isolated clone of HEAD."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = Path("scripts/git-hooks/pre-commit")


def repo_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or not path.parts or any(
        part in ("..", ".git") for part in path.parts
    ):
        raise ValueError(f"not a repository-relative path: {value}")
    return path


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=False)


def checked(command: list[str], cwd: Path) -> str:
    result = run(command, cwd)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)} exited {result.returncode}:\n{result.stdout}")
    return result.stdout


def copy_file(source: Path, relative: Path, clone: Path) -> None:
    destination = clone / relative
    if not destination.resolve().is_relative_to(clone):
        raise ValueError(f"destination escapes clone: {relative}")
    if not source.is_file():
        raise ValueError(f"source is not a file: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replace", action="append", default=[], metavar="REPO_PATH=LOCAL_FILE")
    parser.add_argument("--stage", action="append", default=[], metavar="REPO_PATH")
    parser.add_argument("--keep", action="store_true", help="keep the temporary clone")
    args = parser.parse_args(argv)
    temporary = Path(tempfile.mkdtemp(prefix="hook-probe-")).resolve()
    clone = temporary / "repo"
    try:
        replacements = []
        for value in args.replace:
            relative, separator, source = value.partition("=")
            if not separator or not source:
                raise ValueError("--replace requires REPO_PATH=LOCAL_FILE")
            replacements.append((repo_path(relative), Path(source).resolve()))
        staged = [repo_path(value) for value in args.stage]
        # HEAD, rather than the source index, determines the cloned baseline.
        command = ["git", "clone", "--local", str(ROOT), str(clone)]
        try:
            result = subprocess.run(command, cwd=ROOT, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=60, check=False)
        except subprocess.TimeoutExpired:
            result = None
        if result is None or result.returncode:
            if clone.exists():
                shutil.rmtree(clone)
            checked(["git", "clone", "--no-local", str(ROOT), str(clone)], ROOT)
        checked(["git", "config", "core.hooksPath", "scripts/git-hooks"], clone)
        copy_file(ROOT / HOOK, HOOK, clone)
        written = {HOOK}
        for relative, source in replacements:
            copy_file(source, relative, clone)
            written.add(relative)
        for relative in staged:
            source = (ROOT / relative).resolve()
            if not source.is_relative_to(ROOT):
                raise ValueError(f"stage source escapes working tree: {relative}")
            copy_file(source, relative, clone)
            written.add(relative)
        rendered = checked([sys.executable, "scripts/render_harness.py"], clone)
        for line in rendered.splitlines():
            if line.startswith(("WROTE ", "REMOVED ")):
                path = Path(line.split(" ", 1)[1])
                if path.is_absolute():
                    path = path.relative_to(clone)
                written.add(repo_path(str(path)))
        checked(["git", "add", "--", *sorted(str(path) for path in written)], clone)
        result = run(["git", "-c", "user.name=Hook Probe", "-c",
                      "user.email=hook-probe@example.invalid", "-c", "commit.gpgsign=false",
                      "commit", "--allow-empty", "-m", "hook probe"], clone)
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
        print(f"HOOK-CLONE {clone}")
        print(f"HOOK-EXIT {result.returncode}")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"hook_probe.py: {error}", file=sys.stderr)
        return 2
    finally:
        if not args.keep:
            shutil.rmtree(temporary)


if __name__ == "__main__":
    raise SystemExit(main())
