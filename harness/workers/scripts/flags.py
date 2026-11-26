"""Agent argv builders imported by spawn.py. Not a CLI.

Codex argv comes from codex-ops (codex_client.tui_args).
Claude gets the worker settings of docs/specs/escalation.md item 7, and
`--model` and `--effort` when the caller supplies them.
"""
from __future__ import annotations

import json

import codex_client  # scripts/codex_client.py -> ../../codex-ops/scripts/client.py

CodexOpsError = codex_client.CodexOpsError

def codex_args(model: str | None = None, effort: str | None = None) -> list[str]:
    # codex-ops builds the argv and pins the model and effort
    # (d-ah-20261119-175814; d-ah-20261119-181603).
    # A caller may restate the pin but not change it. Both refusals, and the
    # binary's, are CodexOpsError.
    if ((model is not None and model != codex_client.MODEL)
            or (effort is not None and effort != codex_client.TUI_EFFORT)):
        raise codex_client.CodexOpsError(
            "argument", f"codex runs codex-ops' pin {codex_client.MODEL}/{codex_client.TUI_EFFORT}, "
            f"not {model or codex_client.MODEL}/{effort or codex_client.TUI_EFFORT}")
    return codex_client.tui_args()


# A Claude Code worker does not end its turn to wait (docs/specs/escalation.md
# item 7): no background tasks, a foreground command not cut off before 24
# hours, and no Monitor, Agent or Workflow tool.
CLAUDE_WORKER_ENV = {
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
    "BASH_DEFAULT_TIMEOUT_MS": "86400000",
    "BASH_MAX_TIMEOUT_MS": "86400000",
}
CLAUDE_DENIED_TOOLS = ("Monitor", "Agent", "Workflow")


def claude_args(model: str | None = None, effort: str | None = None) -> list[str]:
    # The observed default is auto mode. A model id and an effort level,
    # when the caller passes them, are `--model` and `--effort`, passed as
    # given. The denied tools are one `=` word: the spaced form takes every
    # later word, the prompt among them.
    argv = ["--settings", json.dumps({"env": CLAUDE_WORKER_ENV}),
            "--disallowedTools=" + ",".join(CLAUDE_DENIED_TOOLS)]
    if model:
        argv += ["--model", model]
    if effort:
        argv += ["--effort", effort]
    return argv


def args_for(
    kind: str,
    model: str | None = None,
    effort: str | None = None,
) -> list[str]:
    if kind == "codex":
        # Omitted model and effort land on codex-ops' pin.
        return codex_args(model, effort)
    if kind == "claude":
        return claude_args(model, effort)
    if model or effort:
        raise ValueError("kind")
    return []
