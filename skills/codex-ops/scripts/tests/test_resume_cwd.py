"""A resume launched by the client runs in the caller's cwd, not the process's.

`codex exec resume` takes no -C and runs in the process cwd (measured
2026-10-03 on 0.159.3, again 2026-11-09 on 0.167.0), so the client itself
must start the process there.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import client  # noqa: E402

FAILURE = "f-ah-20261005-012844"


def test_resume_starts_process_in_caller_cwd(tmp_path, monkeypatch):
    opened = tmp_path / "opened"
    elsewhere = tmp_path / "elsewhere"
    opened.mkdir()
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(client, "check_version", lambda *a, **k: "test", raising=False)
    seen = {}

    def runner(argv, *, cwd, env, timeout, input):
        seen["cwd"] = cwd
        answer = argv[argv.index("-o") + 1]
        Path(answer).write_text("ok", encoding="utf-8")
        events = [{"type": "thread.started", "thread_id": "t-1"},
                  {"type": "turn.completed", "usage": {}}]
        return 0, "\n".join(json.dumps(e) for e in events) + "\n", ""

    run = client.run_exec("say ok", access=client.WORKSPACE_WRITE, cwd=opened,
                          resume="t-1", runner=runner)
    assert run.payload == "ok"
    assert Path(seen["cwd"]).resolve() == opened.resolve()
    print(f"protected {FAILURE}: read docs/failures/failures.jsonl id {FAILURE} for the reason")
