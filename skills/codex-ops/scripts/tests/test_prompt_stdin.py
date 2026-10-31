"""Prompt transport contract: docs/specs/codex-prompt-stdin.md."""
import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest

spec = importlib.util.spec_from_file_location(
    "prompt_stdin_codex_client", Path(__file__).resolve().parents[1] / "client.py"
)
client = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = client
spec.loader.exec_module(client)


@pytest.mark.parametrize("resume", [None, "stdin-thread"])
def test_run_exec_sends_the_exact_prompt_on_stdin(monkeypatch, tmp_path, resume):
    monkeypatch.setattr(client, "check_version", lambda *a, **kw: client.TESTED_VERSION)
    prompt = "  Read 資料🙂\r\nKeep tabs\tand trailing whitespace. \n"

    def runner(argv, *, cwd, env, timeout, input=None):
        assert argv[-1] == "-"
        assert prompt not in argv
        assert input == prompt.encode("utf-8")
        assert argv[:4] == (["codex", "exec", "resume", resume] if resume
                            else ["codex", "exec", "--sandbox", client.READ_ONLY])
        Path(argv[argv.index("-o") + 1]).write_text("received", encoding="utf-8")
        events = [{"type": "thread.started", "thread_id": "stdin-thread"},
                  {"type": "turn.completed", "usage": {}}]
        return 0, "\n".join(json.dumps(event) for event in events), ""

    run = client.run_exec(prompt, access=client.READ_ONLY, cwd=tmp_path,
                          resume=resume, runner=runner)
    assert run.payload == "received"
    assert run.thread_id == "stdin-thread"


@pytest.mark.parametrize("resume", [None, "stdin-thread"])
def test_large_prompt_reaches_a_codex_process_intact(monkeypatch, tmp_path, resume):
    # Use the real subprocess boundary; satisfy admission as the existing guards do.
    monkeypatch.setattr(client, "check_version", lambda *a, **kw: client.TESTED_VERSION)
    executable = tmp_path / "codex"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "assert sys.argv[-1] == '-'\n"
        "Path(os.environ['PROMPT_CAPTURE']).write_bytes(sys.stdin.buffer.read())\n"
        "Path(sys.argv[sys.argv.index('-o') + 1]).write_text('received', encoding='utf-8')\n"
        "print(json.dumps({'type': 'thread.started', 'thread_id': 'stdin-thread'}))\n"
        "print(json.dumps({'type': 'turn.completed', 'usage': {}}))\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    capture = tmp_path / "stdin.bin"
    monkeypatch.setenv("PROMPT_CAPTURE", str(capture))
    # Exactly 1.5 MiB of UTF-8, including CRLF and trailing whitespace.
    unit = "資料🙂\r\n"
    prompt = unit * (1572864 // len(unit.encode("utf-8")))
    assert len(prompt.encode("utf-8")) == 1572864

    run = client.run_exec(prompt, access=client.READ_ONLY, cwd=tmp_path, resume=resume)

    assert capture.read_bytes() == prompt.encode("utf-8")
    assert run.payload == "received"
    assert run.thread_id == "stdin-thread"


@pytest.mark.parametrize("resume", [None, "stdin-thread"])
def test_exec_argv_stdin_transport_is_opt_in(monkeypatch, tmp_path, resume):
    monkeypatch.setattr(client, "check_version", lambda *a, **kw: client.TESTED_VERSION)
    prompt = "  Read 資料🙂\r\nKeep trailing whitespace. \n"
    argv = client.exec_argv(prompt, access=client.READ_ONLY, cwd=tmp_path, resume=resume)
    assert argv[-1] == prompt
    stdin_argv = client.exec_argv(prompt, access=client.READ_ONLY, cwd=tmp_path,
                                resume=resume, prompt_stdin=True)
    assert stdin_argv == argv[:-1] + ["-"]
