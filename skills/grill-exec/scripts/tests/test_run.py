"""Tests for the driver's refusals. No herdr, no model call, no network.

Nothing here spawns a worker. What is worth pinning is the set of places the
driver must refuse rather than proceed, because every one of them is a way a
run could end up reading as a pass when nothing was checked.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run as run_mod  # noqa: E402
from test_phases import GOOD, NO_COMMAND, write  # noqa: E402


def test_outside_a_herdr_pane_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("HERDR_ENV", raising=False)
    code = run_mod.main(["run", "--plan", str(write(tmp_path, GOOD)), "--cwd", str(tmp_path), "--model", "caller-model"])
    assert code == 2


def test_herdr_pane_missing_its_ids_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    monkeypatch.delenv("HERDR_TAB_ID", raising=False)
    monkeypatch.delenv("HERDR_WORKSPACE_ID", raising=False)
    code = run_mod.main(["run", "--plan", str(write(tmp_path, GOOD)), "--cwd", str(tmp_path), "--model", "caller-model"])
    assert code == 2


def test_plan_subcommand_grades_the_plan_without_herdr(tmp_path: Path) -> None:
    assert run_mod.main(["plan", "--plan", str(write(tmp_path, GOOD))]) == 0
    assert run_mod.main(["plan", "--plan", str(write(tmp_path, NO_COMMAND))]) == 1


def test_a_non_git_cwd_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w:p1")
    monkeypatch.setenv("HERDR_TAB_ID", "w:t1")
    monkeypatch.setenv("HERDR_WORKSPACE_ID", "w")
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(run_mod.RunError):
        run_mod.check_worktree(plain)


def test_validation_that_cannot_run_is_unevaluated_not_passed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_mod, "VERIFY_RUN", tmp_path / "absent" / "run.sh")
    out = run_mod.run_validation("true", tmp_path, tmp_path / "r.json")
    assert out["status"] == run_mod.UNEVALUATED
    assert out["status"] != run_mod.PASSED


def test_validation_records_the_receipt_path_on_a_real_run(tmp_path: Path) -> None:
    if not run_mod.VERIFY_RUN.exists():
        pytest.skip("harness/verify/run.sh is not installed here")
    receipt = tmp_path / "receipts" / "v1.json"
    out = run_validation_in(tmp_path, receipt)
    assert out["status"] == run_mod.PASSED
    body = json.loads(receipt.read_text(encoding="utf-8"))
    assert body["exit"] == 0
    assert body["argv"][:3] == ["bash", "-c", "true"]


def run_validation_in(tmp_path: Path, receipt: Path) -> dict:
    return run_mod.run_validation("true", tmp_path, receipt)


def test_empty_stdout_from_a_herdr_script_is_an_error_not_a_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # herdr-ops: a usage error argparse itself rejects exits 2 with usage on
    # stderr and an empty stdout, so an orchestrator parsing stdout gets "".
    fake = tmp_path / "ops"
    fake.mkdir()
    script = fake / "spawn.py"
    script.write_text("import sys\nsys.stderr.write('usage: ...')\nsys.exit(2)\n", encoding="utf-8")
    monkeypatch.setattr(run_mod, "HERDR_OPS", fake)
    with pytest.raises(run_mod.RunError):
        run_mod._json_call("spawn.py")


def test_missing_herdr_script_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_mod, "HERDR_OPS", tmp_path / "nowhere")
    with pytest.raises(run_mod.RunError):
        run_mod._json_call("pin_check.py")


def test_status_of_an_unknown_run_dir_is_two(tmp_path: Path) -> None:
    assert run_mod.main(["status", "--run-dir", str(tmp_path / "nope")]) == 2


def test_status_reads_a_written_state(tmp_path: Path) -> None:
    state = {
        "phases": [{"phase": 1, "name": "土台", "status": run_mod.PASSED}],
        "verdict": run_mod.UNEVALUATED,
        "verification": "not wired",
    }
    run_mod.write_state(tmp_path, state)
    # unevaluated is not failed: status is three-valued like the run.
    assert run_mod.main(["status", "--run-dir", str(tmp_path)]) == 2
    state["verdict"] = run_mod.FAILED
    run_mod.write_state(tmp_path, state)
    assert run_mod.main(["status", "--run-dir", str(tmp_path)]) == 1
    state["verdict"] = run_mod.PASSED
    run_mod.write_state(tmp_path, state)
    assert run_mod.main(["status", "--run-dir", str(tmp_path)]) == 0


# Phase numbering. grill-plan writes `### Phase N` with the plan's own N, so a
# plan whose first phase is 0 is ordinary, not a special case.
PHASES_FROM_ZERO = [{"n": 0}, {"n": 1}, {"n": 2}]


def test_only_is_not_filtered_by_the_start_default() -> None:
    assert run_mod.select_phases(PHASES_FROM_ZERO, 1, 0) == [{"n": 0}]


def test_only_picks_exactly_one_phase() -> None:
    assert run_mod.select_phases(PHASES_FROM_ZERO, 0, 2) == [{"n": 2}]


def test_only_naming_no_phase_is_refused_with_the_numbers_named() -> None:
    with pytest.raises(run_mod.RunError) as exc:
        run_mod.select_phases(PHASES_FROM_ZERO, 0, 7)
    assert "0, 1, 2" in str(exc.value)


def test_start_keeps_the_tail_of_the_plan() -> None:
    assert run_mod.select_phases(PHASES_FROM_ZERO, 1, None) == [{"n": 1}, {"n": 2}]


def test_start_past_every_phase_is_refused() -> None:
    with pytest.raises(run_mod.RunError):
        run_mod.select_phases(PHASES_FROM_ZERO, 9, None)


# The environment a Validation certifies. A receipt that was produced in a
# different environment than the plan was measured in is worse than no receipt:
# it is a red, or a green, about another machine.


def test_validation_inherits_the_environment_run_py_was_started_in(tmp_path: Path) -> None:
    """A login shell would not. On macOS `/etc/profile` runs `path_helper`,
    which hoists `/usr/bin` in front of whatever the owner put on PATH, so
    `python3` under `bash -lc` can be an interpreter the plan never measured.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = bin_dir / "grill-exec-probe"
    marker.write_text("#!/bin/sh\necho FOUND-THE-CALLERS-PATH\n")
    marker.chmod(0o755)

    import os
    import subprocess as sp

    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    script = (
        f"import sys; sys.path.insert(0, {str(Path(run_mod.__file__).parent)!r});"
        " import run;"
        f" r = run.run_validation('grill-exec-probe', {str(tmp_path)!r},"
        f" __import__('pathlib').Path({str(tmp_path / 'r.json')!r}));"
        " print(r['status'], r['stdout_tail'].strip())"
    )
    out = sp.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    assert "FOUND-THE-CALLERS-PATH" in out.stdout, out.stderr
    assert out.stdout.split()[0] == run_mod.PASSED


def test_the_validation_shell_is_not_a_login_shell(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: dict[str, list[str]] = {}

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(argv, **kwargs):  # noqa: ANN001, ANN202
        seen["argv"] = argv
        return _Proc()

    monkeypatch.setattr(run_mod.subprocess, "run", fake_run)
    run_mod.run_validation("true", tmp_path, tmp_path / "r.json")
    argv = seen["argv"]
    assert "-lc" not in argv and "-l" not in argv
    assert argv[-2:] == ["-c", "true"]


def test_grok_without_a_model_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HERDR_ENV", "1")
    code = run_mod.main(["run", "--plan", str(write(tmp_path, GOOD)), "--cwd", str(tmp_path)])
    assert code == 2


def test_codex_spawn_omits_the_model_and_lands_on_the_pin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # No --model for codex: spawn.py then pins codex-ops' model. Nothing runs;
    # the first herdr-ops call is captured and the phase stops there.
    calls: list[tuple[str, ...]] = []

    def fake_call(script: str, *argv: str) -> dict:
        calls.append((script, *argv))
        return {"error": {"code": "stub", "message": "not run in tests"}}

    monkeypatch.setattr(run_mod, "_json_call", fake_call)
    doc = run_mod.phases_mod.load(write(tmp_path, GOOD))
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    record = run_mod.drive_phase(doc["phases"][0], doc, tmp_path, run_dir, "codex", None, None)
    assert record["stage"] == "spawn"
    spawn = calls[0]
    assert spawn[0] == "spawn.py"
    assert "--model" not in spawn
    assert spawn[spawn.index("--kind") + 1] == "codex"


def test_the_spawn_is_given_the_worktree_it_validated(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """--cwd was validated and then never passed on.

    spawn.py's default is `args.cwd or os.getcwd()`, so a run whose --cwd is
    not the driving session's own directory created the worker's tab in the
    wrong tree. Nothing in the run would have said so: every phase that ever
    landed correctly did it because the two directories happened to agree.
    """
    calls: list[tuple[str, ...]] = []

    def fake_call(script: str, *argv: str) -> dict:
        calls.append((script, *argv))
        return {"error": {"code": "stub", "message": "not run in tests"}}

    monkeypatch.setattr(run_mod, "_json_call", fake_call)
    doc = run_mod.phases_mod.load(write(tmp_path, GOOD))
    worktree = tmp_path / "lane"
    worktree.mkdir()
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    record = run_mod.drive_phase(doc["phases"][0], doc, worktree, run_dir,
                                 "codex", None, None)
    assert record["stage"] == "spawn"
    spawn = calls[0]
    assert "--cwd" in spawn, spawn
    assert spawn[spawn.index("--cwd") + 1] == str(worktree)
