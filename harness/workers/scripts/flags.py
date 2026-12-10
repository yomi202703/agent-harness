"""Agent argv builders imported by spawn.py. Not a CLI.

Codex argv comes from the Codex client (codex_client.tui_args), with the model
and effort of the role's choice in place of the client's pin.
Claude gets the settings every Claude role carries (docs/specs/model-choice.md
item 1), the worker settings of docs/specs/escalation.md item 7 for a lane
worker, and `--model` and `--effort` as chosen.
"""
from __future__ import annotations

import json

import codex_client

CodexOpsError = codex_client.CodexOpsError


def codex_args(model: str, effort: str) -> list[str]:
    # the Codex client builds the argv; the role's choice takes the place of its pin
    # (docs/specs/model-choice.md item 3). Both refusals, and the binary's,
    # are CodexOpsError.
    return codex_client.tui_args(choice={"model": model, "effort": effort})


# A Claude Code worker does not end its turn to wait (docs/specs/escalation.md
# item 7): no background tasks, a foreground command not cut off before 24
# hours, and no Monitor, Agent or Workflow tool.
CLAUDE_WORKER_ENV = {
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
    "BASH_DEFAULT_TIMEOUT_MS": "86400000",
    "BASH_MAX_TIMEOUT_MS": "86400000",
}
CLAUDE_DENIED_TOOLS = ("Monitor", "Agent", "Workflow")

# The investigate agent's shell commands start in the main checkout it was
# started in: a folder a command went into does not carry over to the next call
# (docs/specs/stay-in-main.md item 1). No other role has it.
CLAUDE_INVESTIGATE_ENV = {"CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR": "1"}

# What every Claude role carries in its `--settings` (docs/specs/model-choice.md
# item 1): fast mode off entirely, `ultrathink` and the dynamic workflows
# (the `Workflow` tool, the `ultracode` keyword and setting) turned off.
CLAUDE_ROLE_ENV = {
    "CLAUDE_CODE_DISABLE_FAST_MODE": "1",
    "CLAUDE_CODE_DISABLE_ULTRATHINK": "1",
    "CLAUDE_CODE_DISABLE_WORKFLOWS": "1",
}


def claude_role_settings(*, available_model: str | None = None, worker_env: dict | None = None) -> dict:
    """The `--settings` object of a Claude role.

    `fastMode` false and `switchModelsOnFlag` false (a request Claude flags is
    not moved to another model) beside the role env. `available_model`, the
    role's own model, becomes an `availableModels` allowlist holding only it,
    which a pane worker and the Supervisor's try carry so that Claude Code
    shows no model-switching choice and a chosen id the allowlist does not
    match shows as another model in the transcript. The Supervisor's list read
    and a `-p` check pass none.
    """
    settings = {"env": {**(worker_env or {}), **CLAUDE_ROLE_ENV},
                "fastMode": False, "switchModelsOnFlag": False}
    if available_model:
        settings["availableModels"] = [available_model]
    return settings


def claude_args(model: str, effort: str, *, worker: bool = True, hooks: dict | None = None) -> list[str]:
    # The observed default is auto mode. The model id and the effort level are
    # `--model` and `--effort`, passed as given. The denied tools are one `=`
    # word: the spaced form takes every later word, the prompt among them.
    # A lane worker also carries the worker env and denies Monitor, Agent and
    # Workflow; the investigate agent (`worker=False`) keeps every tool but
    # Workflow, which CLAUDE_CODE_DISABLE_WORKFLOWS removes, and carries its
    # own env. `hooks` are those this launch alone registers, which every
    # session of it runs beside the user settings' own.
    settings = claude_role_settings(available_model=model,
                                    worker_env=CLAUDE_WORKER_ENV if worker else CLAUDE_INVESTIGATE_ENV)
    if hooks:
        settings["hooks"] = hooks
    argv = ["--settings", json.dumps(settings)]
    if worker:
        argv.append("--disallowedTools=" + ",".join(CLAUDE_DENIED_TOOLS))
    return argv + ["--model", model, "--effort", effort]
