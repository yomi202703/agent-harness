from __future__ import annotations

import json

import codex_client

CodexOpsError = codex_client.CodexOpsError


def codex_args(model: str, effort: str) -> list[str]:
    return codex_client.tui_args(choice={"model": model, "effort": effort})


CLAUDE_WORKER_ENV = {
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
    "BASH_DEFAULT_TIMEOUT_MS": "2147483647",
    "BASH_MAX_TIMEOUT_MS": "2147483647",
}
CLAUDE_FULLAUTO_WORKER_ENV = {
    "CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP": "1",
    "BASH_DEFAULT_TIMEOUT_MS": "2147483647",
    "BASH_MAX_TIMEOUT_MS": "2147483647",
}
CLAUDE_DENIED_TOOLS = ("Monitor", "Agent", "Workflow", "SendMessage")
CLAUDE_INVESTIGATE_DENIED_TOOLS = ("SendMessage",)

CLAUDE_INVESTIGATE_ENV = {"CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR": "1"}

CLAUDE_ROLE_ENV = {
    "CLAUDE_CODE_DISABLE_FAST_MODE": "1",
    "CLAUDE_CODE_DISABLE_ULTRATHINK": "1",
    "CLAUDE_CODE_DISABLE_WORKFLOWS": "1",
}


def claude_role_settings(*, available_model: str | None = None, worker_env: dict | None = None) -> dict:
    settings = {"env": {**(worker_env or {}), **CLAUDE_ROLE_ENV},
                "fastMode": False, "switchModelsOnFlag": False, "crossSessionInbound": "refuse"}
    if available_model:
        settings["availableModels"] = [available_model]
    return settings


def claude_args(model: str, effort: str, *, worker: bool = True, hooks: dict | None = None,
                fullauto: bool = False) -> list[str]:
    environment = CLAUDE_FULLAUTO_WORKER_ENV if fullauto else CLAUDE_WORKER_ENV if worker else CLAUDE_INVESTIGATE_ENV
    settings = claude_role_settings(available_model=model, worker_env=environment)
    if hooks:
        settings["hooks"] = hooks
    argv = ["--settings", json.dumps(settings)]
    argv.append("--disallowedTools=" + ",".join(CLAUDE_DENIED_TOOLS if worker else CLAUDE_INVESTIGATE_DENIED_TOOLS))
    return argv + ["--model", model, "--effort", effort]
