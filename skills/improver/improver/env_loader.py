"""Auto-load .env from skill dir + target repo into os.environ.

Resolution order (later wins, but only for keys not already set in the live env):
  1. ~/.codex/skills/improver/.env, falling back to the legacy Codex copy during migration
  2. <repo>/.env                     (target project override)

Already-exported shell variables always win.
"""
from __future__ import annotations

import os
from pathlib import Path

from improver.bootstrap import SKILL_ENV, _parse_env

REQUIRED_KEYS = (
    "WORKER_LLM_BASE_URL",
    "WORKER_LLM_API_KEY",
    "WORKER_LLM_MODEL",
    "WORKER_LLM_PROVIDER",
)


def _load_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        return _parse_env(path.read_text())
    except OSError:
        return {}


def load_env(repo: str | Path | None = None) -> dict[str, str]:
    """Populate os.environ from skill + target .env.

    Returns the dict of values applied (post-resolution). Does NOT overwrite
    keys already set in the live environment.
    """
    merged: dict[str, str] = {}
    merged.update(_load_file(SKILL_ENV))
    if repo:
        merged.update(_load_file(Path(repo).resolve() / ".env"))
    for k, v in merged.items():
        if k not in os.environ and v:
            os.environ[k] = v
    return merged


def missing_required(repo: str | Path | None = None) -> list[str]:
    """Return required keys that are still unset after load_env()."""
    load_env(repo)
    return [k for k in REQUIRED_KEYS if not os.environ.get(k)]
