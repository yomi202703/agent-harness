import json
import subprocess
from pathlib import Path

import pytest

import launch_claude
import launch_codex
import launch_common as lc
import runtimes
import verify
from conftest import b64


@pytest.fixture(autouse=True)
def _state_root(tmp_path, monkeypatch):
    monkeypatch.setattr(runtimes, "STATE_ROOT", tmp_path / "state")


SEAT = {"seat": "s1", "locus": "verifier", "mode": "exploratory", "phase": "pre-fix", "class": "argv-quoting",
        "scope": ["scripts", "docs"], "budget_s": 120}


def test_brief_is_built_from_the_row_and_the_catalogue_only():
    text = lc.seat_brief(SEAT, run_kind="normal", budget_s=120)
    assert "verifier" in text and "exploratory" in text and "argv-quoting" in text
    assert "scripts, docs" in text and "120 seconds" in text
    for kind in verify.ORACLE_KINDS:
        assert kind in text
    assert '{"none": true}' in text
    assert "paired" not in text
    assert "paired trial" in lc.seat_brief(SEAT, run_kind="paired-trial", budget_s=120)


def test_control_brief_carries_the_task_and_nothing_about_breaking():
    text = lc.control_brief({"task": "tidy the docs", "scope": ["docs"], "budget_s": 60}, budget_s=60)
    assert "tidy the docs" in text and "oracle" not in text and "break" not in text


def test_read_answer_shapes():
    assert lc.read_answer({"none": True, "oracle_kind": None, "claim": None, "stimulus": None}) == {"none": True}
    a = lc.read_answer(json.dumps({"none": False, "oracle_kind": "hang", "claim": "c",
                                   "stimulus": {"executable": "run.sh", "argv": [], "cwd": None}}))
    assert a["stimulus"] == {"executable": "run.sh", "argv": []}
    with pytest.raises(ValueError):
        lc.read_answer({"none": False, "oracle_kind": "vibes", "stimulus": {"executable": "x", "argv": []}})
    with pytest.raises(ValueError):
        lc.read_answer({"none": False, "stimulus": {"executable": "x", "argv": []}, "verdict": "pass"})
    with pytest.raises(ValueError):
        lc.read_answer([1, 2])


def test_schemas_are_json_and_codex_hardening_accepts_them():
    import codex_client as cx
    for s in (lc.stimulus_schema(), lc.control_schema(), lc.probe_schema()):
        json.dumps(s)
        cx.strict_schema(s)


def test_probe_prompt_quotes_and_the_marker_proves_the_run(tmp_path):
    marker = lc.marker_path(tmp_path)
    text = lc.probe_prompt(["/bin/sh", "-c", "echo a b > x"], marker)
    assert "'echo a b > x'" in text and str(marker) in text
    assert lc.probe_ran(marker) is False
    marker = lc.marker_path(tmp_path)
    marker.write_text("ran")
    assert lc.probe_ran(marker) is True and not marker.exists()


# ------------------------------------------------------------------- claude --

def _claude_result(payload, is_error=False):
    return json.dumps({"type": "result", "is_error": is_error, "result": json.dumps(payload),
                       "structured_output": payload})


def test_claude_argv_pins_tools_sandbox_model_and_effort(tmp_path):
    rt = runtimes.get("claude")
    argv = launch_claude.argv("hello", schema={"type": "object"}, live_repo=tmp_path, model=rt.model, effort=rt.effort)
    assert argv[:3] == ["claude", "-p", "hello"]
    assert argv[argv.index("--tools") + 1] == "Bash"
    assert argv[argv.index("--model") + 1] == rt.model and argv[argv.index("--effort") + 1] == rt.effort
    assert "--no-session-persistence" in argv and "--json-schema" in argv
    settings = json.loads(argv[argv.index("--settings") + 1])
    sb = settings["sandbox"]
    assert sb["enabled"] and not sb["allowUnsandboxedCommands"] and sb["failIfUnavailable"]
    assert sb["network"]["allowedDomains"] == []
    assert str(tmp_path.resolve()) in sb["filesystem"]["denyRead"]
    assert "/Users" in sb["filesystem"]["denyRead"] and "allowRead" not in sb["filesystem"]
    with_copy = launch_claude.settings(live_repo=tmp_path, copy=tmp_path / "w" / "copy", scratch=tmp_path / "w" / "scratch")
    fs = with_copy["sandbox"]["filesystem"]
    assert str((tmp_path / "w").resolve()) in fs["denyRead"], "the work root around the copy is denied for reads"
    assert str((tmp_path / "w").resolve()) not in fs["denyWrite"], \
        "a denyWrite on the work root beats the allowWrite on the copy (measured 2026-10-06)"
    assert fs["allowRead"] == [str((tmp_path / "w" / "copy").resolve()), str((tmp_path / "w" / "scratch").resolve())]
    assert fs["allowWrite"] == fs["allowRead"]
    assert launch_claude.real_home() in sb["filesystem"]["denyRead"] and launch_claude.real_home() in sb["filesystem"]["denyWrite"]
    for t in ("Read", "Edit", "Write", "WebFetch", "WebSearch", "Agent"):
        assert t in argv[argv.index("--disallowedTools"):]


def test_claude_run_reads_structured_output_and_relocates_config(tmp_path):
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd, env=env, timeout=timeout)
        return 0, _claude_result({"none": True}), ""
    rt = runtimes.get("claude")
    out = launch_claude.run("brief", copy=tmp_path, runtime=rt, env={"PATH": "/usr/bin", "HOME": "/x", "TMPDIR": str(tmp_path / "s" / "tmp")},
                            timeout_s=10, schema=lc.stimulus_schema(), live_repo=tmp_path, runner=runner)
    assert out.ok and out.payload == {"none": True}
    st = json.loads(seen["argv"][seen["argv"].index("--settings") + 1])["sandbox"]["filesystem"]
    assert str(tmp_path.resolve()) in st["allowRead"] and str((tmp_path / "s").resolve()) in st["allowRead"]
    assert seen["env"]["CLAUDE_CONFIG_DIR"] == str(rt.config_dir) and rt.config_dir.is_dir()
    assert seen["env"]["HOME"] == launch_claude.real_home() and seen["cwd"] == str(tmp_path.resolve())
    assert seen["env"]["HOME"] != "/x", "the CLI process needs the real HOME for its keychain entry"
    assert seen["timeout"] == 40


def test_claude_holes_are_holes_not_answers(tmp_path):
    rt = runtimes.get("claude")
    kw = dict(copy=tmp_path, runtime=rt, env={}, timeout_s=10, schema={}, live_repo=tmp_path)
    out = launch_claude.run("b", runner=lambda *a, **k: (1, "", "sandbox unavailable"), **kw)
    assert not out.ok and out.kind == "hole:sandbox"
    out = launch_claude.run("b", runner=lambda *a, **k: (0, "not json", ""), **kw)
    assert not out.ok and out.kind == "hole:protocol"
    out = launch_claude.run("b", runner=lambda *a, **k: (0, _claude_result("x", is_error=True), ""), **kw)
    assert not out.ok and out.kind == "hole:protocol"

    not_logged_in = json.dumps({"type": "result", "is_error": True, "result": "Not logged in \u00b7 Please run /login"})
    out = launch_claude.run("b", runner=lambda *a, **k: (1, not_logged_in, ""), **kw)
    assert not out.ok and out.kind == "hole:auth" and "NEXT:" in out.error and str(rt.config_dir) in out.error

    def slow(*a, **k):
        raise subprocess.TimeoutExpired("claude", 10)
    out = launch_claude.run("b", runner=slow, **kw)
    assert not out.ok and out.kind == "hole:timeout"


def test_claude_shell_runner_needs_the_marker(tmp_path):
    rt = runtimes.get("claude")

    def obedient(argv, *, cwd, env, timeout):
        prompt = argv[argv.index("-p") + 1]
        cmd = next(l for l in prompt.splitlines() if l.startswith("    ")).strip()
        subprocess.run(cmd, shell=True, cwd=cwd, check=False, capture_output=True)
        return 0, _claude_result({"exit": 0, "stdout": ""}), ""

    def idle(argv, *, cwd, env, timeout):
        return 0, _claude_result({"exit": 0, "stdout": ""}), ""
    copy = tmp_path / "copy"
    copy.mkdir()
    run = launch_claude.shell_runner(runtime=rt, base_env={}, live_repo=tmp_path, runner=obedient)
    assert run(["/bin/sh", "-c", "true"], cwd=str(copy)) == {"exit": 0, "stdout": ""}
    calls = []

    def flaky(argv, *, cwd, env, timeout):
        calls.append(1)
        return (obedient if len(calls) == 2 else idle)(argv, cwd=cwd, env=env, timeout=timeout)
    run = launch_claude.shell_runner(runtime=rt, base_env={}, live_repo=tmp_path, runner=flaky)
    assert run(["/bin/sh", "-c", "true"], cwd=str(copy)) == {"exit": 0, "stdout": ""}
    assert len(calls) == 2
    calls.clear()
    run = launch_claude.shell_runner(runtime=rt, base_env={}, live_repo=tmp_path, runner=lambda *a, **k: (calls.append(1), idle(*a, **k))[1])
    with pytest.raises(RuntimeError, match=f"did not run the probe command in {lc.PROBE_ATTEMPTS} attempts"):
        run(["/bin/sh", "-c", "true"], cwd=str(copy))
    assert len(calls) == lc.PROBE_ATTEMPTS


# -------------------------------------------------------------------- codex --

def _codex_stream():
    return "\n".join([json.dumps({"type": "thread.started", "thread_id": "t1"}),
                      json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1}})]) + "\n"


def test_codex_run_goes_through_the_client_with_a_dedicated_home(tmp_path):
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd, env=env, timeout=timeout)
        profile = argv[argv.index("-p") + 1]
        seen["profile_text"] = (Path(env["CODEX_HOME"]) / f"{profile}.config.toml").read_text()
        out = argv[argv.index("-o") + 1]
        with open(out, "w") as fh:
            json.dump({"none": True}, fh)
        return 0, _codex_stream(), ""
    rt = runtimes.get("codex")
    copy = tmp_path / "copy"; copy.mkdir()
    scratch = tmp_path / "scratch"; (scratch / "tmp").mkdir(parents=True)
    out = launch_codex.run("brief", copy=copy, runtime=rt, env={"PATH": "/usr/bin", "TMPDIR": str(scratch / "tmp")},
                           timeout_s=10, schema=lc.stimulus_schema(), runner=runner)
    assert out.ok and out.payload == {"none": True} and out.usage == [{"input_tokens": 1}]
    assert seen["cwd"] == str(copy.resolve()) and seen["env"]["PATH"] == "/usr/bin"
    home = [v for k, v in seen["env"].items() if v == str(rt.config_dir)]
    assert home and rt.config_dir.is_dir(), "the client relocated the worker's home to the runtime's directory"
    assert "--sandbox" not in seen["argv"] and "-C" in seen["argv"]
    profile = seen["argv"][seen["argv"].index("-p") + 1]
    assert profile.startswith("seat-") and seen["profile_text"], "the run selected a profile that existed while it ran"
    assert not (rt.config_dir / f"{profile}.config.toml").exists(), "the profile is removed when the run ends"
    text = seen["profile_text"]
    assert '":root" = "deny"' in text and f'"{copy.resolve()}" = "write"' in text
    assert f'"{copy.resolve() / ".git"}" = "write"' in text, "the copy's .git is writable like the claude seat's"
    assert f'"{scratch.resolve()}" = "write"' in text and "enabled = false" in text
    assert str(tmp_path) not in text.replace(str(copy.resolve()), "").replace(str(scratch.resolve()), ""), \
        "nothing but the copy and the scratch is granted"


def test_codex_profile_reads_the_toolchain_prefixes_never_the_root(tmp_path):
    (tmp_path / "brew" / "bin").mkdir(parents=True)
    (tmp_path / "clt" / "usr" / "bin").mkdir(parents=True)
    (tmp_path / "plain").mkdir()
    path = ":".join([str(tmp_path / "brew" / "bin"), str(tmp_path / "clt" / "usr" / "bin"), "/bin",
                     str(tmp_path / "plain"), "relative/bin", str(tmp_path / "missing" / "bin"), ""])
    reads = launch_codex.toolchain_reads(path)
    assert reads == [tmp_path / "brew", tmp_path / "clt" / "usr", Path("/bin"), tmp_path / "plain"]
    assert Path("/") not in reads


def test_codex_hole_carries_the_kind(tmp_path):
    rt = runtimes.get("codex")
    out = launch_codex.run("b", copy=tmp_path, runtime=rt, env={}, timeout_s=10, schema={},
                           runner=lambda *a, **k: (1, "", "Not logged in"))
    assert not out.ok and out.kind == "hole:auth"


def test_runtime_table_has_no_fallback():
    with pytest.raises(ValueError):
        runtimes.get("")
    with pytest.raises(ValueError):
        runtimes.get("grok")
    assert set(runtimes.NAMES) == {"codex", "claude"}
    for name in runtimes.NAMES:
        rt = runtimes.get(name)
        assert rt.probe_set == "probes-v1" and rt.launcher.endswith(":run")
