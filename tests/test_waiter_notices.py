from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.supervisor import supervisor as S

SESSION = dict(key="claude:one", runtime="claude", agent="agent-one")


def run_waiter(directory, capsys):
    spec = importlib.util.spec_from_file_location("waiter_hook", ROOT / "harness/hooks/supervisor_waiter.py")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    status = hook.wait(directory, SESSION["key"], -1)
    return status, capsys.readouterr().err.rstrip("\n")


def test_a_second_notice_written_before_the_first_is_read_does_not_overwrite_it(tmp_path, capsys):
    S.send_notice(tmp_path, SESSION, None, "first notice")
    S.send_notice(tmp_path, SESSION, None, "second notice")
    assert [run_waiter(tmp_path, capsys) for _ in range(2)] == [(2, "first notice"), (2, "second notice")]
