from __future__ import annotations

from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
LOCAL_SKILL_ENV = SKILL_ROOT / ".env"
LEGACY_SKILL_ENV = Path.home() / ".claude" / "lib" / "improver" / ".env"
SKILL_ENV = LOCAL_SKILL_ENV if LOCAL_SKILL_ENV.exists() else LEGACY_SKILL_ENV

GITIGNORE_ENTRIES = [
    ".improver/",
    "# improver: state DB lives here",
]

ENV_REQUIRED_KEYS = ("WORKER_LLM_BASE_URL", "WORKER_LLM_API_KEY", "WORKER_LLM_MODEL", "WORKER_LLM_PROVIDER")


def _parse_env(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        # Tolerate `export VAR=value` (shell-style)
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        k, _, v = line.partition("=")
        k = k.strip()
        if not k or not k[0].isalpha() and k[0] != "_":
            continue
        # Strip surrounding quotes from value
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        out[k] = v
    return out


def _ensure_env(target: Path) -> dict[str, Any]:
    """Make sure target/.env has WORKER_LLM_* keys. Copy from skill .env if missing."""
    if not SKILL_ENV.exists():
        return {"env": "skipped", "reason": f"skill .env not found at {SKILL_ENV}"}
    src = _parse_env(SKILL_ENV.read_text())
    src_missing = [k for k in ENV_REQUIRED_KEYS if not src.get(k)]
    if src_missing:
        return {"env": "skipped", "reason": f"skill .env missing keys: {src_missing}"}

    env_path = target / ".env"
    if not env_path.exists():
        env_path.write_text(SKILL_ENV.read_text())
        env_path.chmod(0o600)
        return {"env": {"action": "created", "path": str(env_path), "keys_added": list(ENV_REQUIRED_KEYS)}}

    existing = _parse_env(env_path.read_text())
    missing = [k for k in ENV_REQUIRED_KEYS if not existing.get(k)]
    if not missing:
        return {"env": {"action": "ok", "path": str(env_path), "keys_added": []}}

    # Append only missing keys (preserve user-managed values)
    appendix = ["", "# Added by improver bootstrap"]
    for k in missing:
        appendix.append(f"export {k}={src[k]}")
    with env_path.open("a") as f:
        f.write("\n".join(appendix) + "\n")
    return {"env": {"action": "appended", "path": str(env_path), "keys_added": missing}}


def _ensure_gitignore(target: Path) -> dict[str, Any]:
    gi = target / ".gitignore"
    existing_lines: list[str] = gi.read_text().splitlines() if gi.exists() else []
    existing_set = {line.strip() for line in existing_lines}
    added: list[str] = []
    for entry in GITIGNORE_ENTRIES:
        if entry.startswith("#"):
            continue
        if entry not in existing_set:
            added.append(entry)
    if not added:
        return {"gitignore": {"action": "ok", "path": str(gi), "added": []}}
    new_text = ("\n".join(existing_lines).rstrip() + "\n\n# improver\n" + "\n".join(added) + "\n") if existing_lines else ("# improver\n" + "\n".join(added) + "\n")
    gi.write_text(new_text)
    return {"gitignore": {"action": "updated", "path": str(gi), "added": added}}


def _ensure_state_dir(target: Path) -> dict[str, Any]:
    d = target / ".improver"
    d.mkdir(exist_ok=True)
    return {"state": {"dir": str(d), "db_path": str(d / "state.db")}}


def bootstrap_project(target: str | Path) -> dict[str, Any]:
    """Initialize a target repo so improver can run against it.

    - copy/merge .env (WORKER_LLM_* keys)
    - append .improver/ to .gitignore
    - create .improver/ directory for project-local state DB
    """
    target = Path(target).resolve()
    if not target.exists() or not target.is_dir():
        return {"status": "error", "error": f"not a directory: {target}"}
    out: dict[str, Any] = {"status": "ok", "target": str(target)}
    out.update(_ensure_env(target))
    out.update(_ensure_gitignore(target))
    out.update(_ensure_state_dir(target))
    return out


def resolve_db_path(repo: str | Path | None) -> Path | None:
    """If repo has been bootstrapped (.improver/ exists), use project-local DB."""
    if not repo:
        return None
    p = Path(repo).resolve() / ".improver" / "state.db"
    if p.parent.exists():
        return p
    return None
