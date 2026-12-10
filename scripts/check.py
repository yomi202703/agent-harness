#!/usr/bin/env python3

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser


ROOT = Path(__file__).resolve().parents[1]


def skill_test_suites() -> list[Path]:
    return sorted(p for p in [*ROOT.glob("skills/*/scripts/tests"), ROOT / "harness/workers/scripts/tests"]
                  if p.is_dir() and any(p.glob("test_*.py")))


def pytest_python() -> str:
    requirements = ROOT / "harness/requirements.txt"
    if not requirements.exists():
        return sys.executable
    sys.path.insert(0, str(ROOT))
    from harness.agent_host import environment
    return str(environment.ensure(requirements))


def route_commands(python: str | None = None) -> list[list[str]]:
    python = python or "<the environment of harness/requirements.txt>"
    return [
        [sys.executable, "scripts/render_harness.py", "--check"],
        [sys.executable, "scripts/skillctl.py", "validate", "--all"],
        [sys.executable, "scripts/check_skill_lifecycle.py"],
        [sys.executable, "scripts/non_grill_inventory.py"],
        [sys.executable, "scripts/check_decision_records.py"],
        [sys.executable, "scripts/check_always_loaded.py", "harness/global/CLAUDE.md"],
        [sys.executable, "scripts/check_failure_records.py"],
        [sys.executable, "scripts/check_records.py"],
        [sys.executable, "scripts/check_doc_roles.py"],
        [sys.executable, "scripts/check_doc_pointers.py"],
        [sys.executable, "scripts/check_repo_doc_pair.py"],
        [sys.executable, "scripts/check_repo_shape.py"],
        [sys.executable, "scripts/check_error_text.py"],
        *([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(path.relative_to(ROOT))]
          for path in sorted((ROOT / "tests").glob("test_*.py"))
          if "def test" in path.read_text(encoding="utf-8")),
        [sys.executable, "scripts/check_test_evidence.py"],
        *([python, "-m", "pytest", "-q", "-p", "no:cacheprovider",
           str(suite.relative_to(ROOT))] for suite in skill_test_suites()),
    ]


def run(command: list[str]) -> tuple[list[str], int, str, float]:
    start = time.monotonic()
    completed = subprocess.run(command, cwd=ROOT, check=False, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return command, completed.returncode, completed.stdout, time.monotonic() - start


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    commands = route_commands(None if args.list else pytest_python())
    if args.list:
        for command in commands:
            print("CHECK " + " ".join(command))
        return 0
    failed = 0
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for command, code, output, seconds in pool.map(run, commands):
            print(f"CHECK {'ok  ' if code == 0 else 'FAIL'} {seconds:6.1f}s " + " ".join(command), flush=True)
            if code:
                failed += 1
                print(output.rstrip(), flush=True)
    print(f"CHECK-SUMMARY {len(commands) - failed}/{len(commands)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
