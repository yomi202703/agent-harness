#!/usr/bin/env python3
"""Render portable Claude and Codex surfaces from canonical harness config."""

from __future__ import annotations

import json
import os
import platform
import re
import shlex
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CLAUDE_GLOBAL = ROOT / "harness" / "global" / "CLAUDE.md"
GENERATED_AGENTS = ROOT / "harness" / "generated" / "AGENTS.md"
CLAUDE_AGENTS = ROOT / "harness" / "agents" / "claude"
CODEX_AGENTS = ROOT / "harness" / "agents" / "codex"
SECRET_PATTERN = re.compile(
    r"(?i)(?:sk-[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9]{12,}|bearer\s+[a-z0-9._-]{12,}|-----BEGIN [A-Z ]+PRIVATE KEY-----)"
)
ENV_REFERENCE = re.compile(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}")
# A claude agent's model tier maps onto the Codex client's one pin, read from its
# client rather than restated here: a copy of the pair drifted to a model the
# catalogue no longer lists. Both tiers get the same pair because the owner
# settled one model and one effort for codex exec dispatches
# (d-ah-20261119-175814; d-ah-20261119-181603; d-ah-20261203-003916 takes the
# workflow roles off the pin; d-ah-20261203-135445, partly superseded
# by d-ah-20261203-224914, leaves four).
sys.path.insert(0, str(ROOT / "harness" / "workers" / "scripts"))
import codex_client  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402
sys.path.append(str(ROOT))
from harness.agent_host import guards  # noqa: E402

MODEL_MAP = {
    "sonnet": (codex_client.MODEL, codex_client.EFFORT),
    "opus": (codex_client.MODEL, codex_client.EFFORT),
}


@dataclass(frozen=True)
class RenderContext:
    repo: Path
    home: Path
    machine: str
    values: dict[str, str]


def load_toml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"config missing: {path}")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = value
    return result


def contains_secret(value: Any) -> bool:
    if isinstance(value, str):
        return bool(SECRET_PATTERN.search(value))
    if isinstance(value, dict):
        for key, item in value.items():
            if re.search(
                r"(?i)(token|secret|password|api[_-]?key|credential|authorization|cookie)",
                str(key),
            ):
                if not (
                    isinstance(item, str)
                    and re.fullmatch(r"\{env:[A-Za-z_][A-Za-z0-9_]*\}", item)
                ):
                    return True
            if contains_secret(item):
                return True
        return False
    if isinstance(value, list):
        return any(contains_secret(item) for item in value)
    return False


def machine_context(
    machine: str | None = None,
    *,
    repo: Path = ROOT,
    home: Path | None = None,
) -> RenderContext:
    resolved_home = (home or Path.home()).resolve()
    name = (
        machine
        or os.environ.get("AGENT_HARNESS_MACHINE")
        or platform.node()
        or "default"
    )
    machines = repo.resolve() / "harness" / "machines"
    config = load_toml(machines / "default.toml")
    overlay = machines / f"{name}.toml"
    if overlay.is_file() and overlay.name != "default.toml":
        config = merge(config, load_toml(overlay))
    if contains_secret(config):
        raise ValueError(f"machine config appears to contain a credential: {overlay}")
    raw = {
        "repo": str(repo.resolve()),
        "home": str(resolved_home),
        "machine": name,
    }
    values: dict[str, str] = {}
    for key, value in config.items():
        if key == "version":
            continue
        if not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"machine value must be scalar: {key}")
        rendered = str(value).format_map(raw | values)
        values[key] = (
            platform.node() if key == "device" and rendered == "auto" else rendered
        )
    return RenderContext(repo.resolve(), resolved_home, name, raw | values)


def split_agent(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        raise ValueError(f"missing frontmatter: {path}")
    metadata: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")
    for key in ("name", "description"):
        if not metadata.get(key):
            raise ValueError(f"missing {key}: {path}")
    return metadata, match.group(2).strip() + "\n"


def render_global() -> str:
    return (
        "<!-- Generated by scripts/render_harness.py. Edit harness/global/CLAUDE.md. -->\n\n"
        + CLAUDE_GLOBAL.read_text(encoding="utf-8").rstrip()
        + "\n"
    )


def render_agent(path: Path) -> tuple[str, str]:
    metadata, body = split_agent(path)
    skill = metadata.get("skills")
    prefix = []
    if skill:
        prefix.append(f"Use the {skill} skill for its workflow and bundled resources.")
    instructions = ("\n".join(prefix) + "\n\n" if prefix else "") + body
    values = [
        f"name = {json.dumps(metadata['name'], ensure_ascii=False)}",
        f"description = {json.dumps(metadata['description'], ensure_ascii=False)}",
        f"developer_instructions = {json.dumps(instructions, ensure_ascii=False)}",
    ]
    declared_model = metadata.get("model")
    if declared_model not in MODEL_MAP:
        raise ValueError(
            f"unknown or missing agent model {declared_model!r}: {path}, "
            f"expected one of {sorted(MODEL_MAP)}"
        )
    codex_model, effort = MODEL_MAP[declared_model]
    values.extend([f'model = "{codex_model}"', f'model_reasoning_effort = "{effort}"'])
    return metadata["name"], "\n".join(values) + "\n"


def expected() -> dict[Path, str]:
    result = {GENERATED_AGENTS: render_global()}
    for source in sorted(CLAUDE_AGENTS.glob("*.md")):
        name, text = render_agent(source)
        result[CODEX_AGENTS / f"{name}.toml"] = text
    return result


def rendered_templates(context: RenderContext) -> tuple[dict[str, Any], dict[str, Any]]:
    """The guards' template and the herdr integration's hooks, filled for this machine."""
    python, repo = context.values["python"], context.repo
    claude = guards.claude_template(python, repo, repo=repo)
    herdr = {surface: guards.herdr_hooks(surface, python, repo, repo=repo) for surface in ("claude", "codex")}
    if contains_secret(claude) or contains_secret(herdr):
        raise ValueError("invalid or secret-bearing hooks config")
    for hooks in (claude.get("hooks", {}), *herdr.values()):
        for _, _, command in guards.declared(hooks):
            for word in shlex.split(command):
                if word.endswith(".py") and word.startswith(str(repo) + "/") and not Path(word).is_file():
                    raise ValueError(f"hook script missing: {word}")
    return claude, herdr


def render_hooks(context: RenderContext) -> tuple[dict[str, Any], dict[str, Any]]:
    """(Claude Code's, Codex's) hooks the install writes into the user's own files, which an agent started in
    herdr reads (docs/specs/tool-approval.md item 4): for Claude Code the guards of the template and the herdr
    integration's hooks, for Codex the latter alone, as a Codex agent is given its guards when it is started."""
    claude, herdr = rendered_templates(context)
    if any(hook.get("asyncRewake") for groups in herdr["codex"].values() for group in groups
           for hook in group["hooks"]):
        raise ValueError("asyncRewake is supported only for Claude Code")
    guard_hooks = claude.get("hooks", {})
    merged_hooks = {event: guard_hooks.get(event, []) + herdr["claude"].get(event, [])
                    for event in [*guard_hooks, *(e for e in herdr["claude"] if e not in guard_hooks)]}
    return {"hooks": merged_hooks}, {"hooks": herdr["codex"]}


def render_settings(context: RenderContext) -> dict[str, Any]:
    """The Claude settings.json keys of the guards' template, hooks aside."""
    claude, _ = rendered_templates(context)
    return {key: value for key, value in claude.items() if key != "hooks"}


def toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(item) for item in value) + "]"
    raise ValueError(f"unsupported TOML value: {value!r}")


def render_mcp(root: Path = ROOT) -> tuple[dict[str, Any], str, list[str]]:
    config = load_toml(root / "harness" / "config" / "mcp.toml")
    if config.get("version") != 1 or contains_secret(config):
        raise ValueError("invalid or secret-bearing MCP config")
    claude: dict[str, Any] = {"mcpServers": {}}
    codex: list[str] = []
    names: list[str] = []
    for server in config.get("servers", []):
        name = server["name"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or name in names:
            raise ValueError(f"invalid or duplicate MCP server name: {name}")
        names.append(name)
        transport = server.get("transport", "stdio")
        shared = {
            key: value
            for key, value in server.items()
            if key not in {"name", "transport"}
        }
        for key, value in shared.get("env", {}).items():
            if not isinstance(value, str):
                raise ValueError(f"MCP env value must be a string: {name}/{key}")
            if "{env:" in value and ENV_REFERENCE.fullmatch(value) is None:
                raise ValueError(f"malformed MCP env reference: {name}/{key}")
            if (
                re.search(r"(?i)(token|secret|password|api.?key)", key)
                and ENV_REFERENCE.fullmatch(value) is None
            ):
                raise ValueError(f"secret MCP env must use {{env:VAR}}: {name}/{key}")
        claude["mcpServers"][name] = {"type": transport, **shared}
        codex.append(f"[mcp_servers.{json.dumps(name)}]")
        for key, value in shared.items():
            if key == "env":
                continue
            codex.append(f"{key} = {toml_value(value)}")
        if shared.get("env"):
            codex.append(f"[mcp_servers.{json.dumps(name)}.env]")
            codex.extend(
                f"{key} = {toml_value(value)}" for key, value in shared["env"].items()
            )
        codex.append("")
    text = "\n".join(codex).rstrip()
    return claude, (text + "\n" if text else ""), names


def runtime_expected(out: Path, context: RenderContext) -> dict[Path, str]:
    claude_hooks, codex_hooks = render_hooks(context)
    claude_mcp, codex_mcp, names = render_mcp(context.repo)
    return {
        out / "claude-hooks.json": json.dumps(
            claude_hooks, ensure_ascii=False, indent=2
        )
        + "\n",
        out / "claude-settings.json": json.dumps(
            render_settings(context), ensure_ascii=False, indent=2
        )
        + "\n",
        out / "codex-hooks.json": json.dumps(codex_hooks, ensure_ascii=False, indent=2)
        + "\n",
        out / "claude-mcp.json": json.dumps(claude_mcp, ensure_ascii=False, indent=2)
        + "\n",
        out / "codex-mcp.toml": codex_mcp,
        out / "manifest.json": json.dumps(
            {
                "version": 1,
                "machine": context.machine,
                "managed_mcp": names,
                "surface_capabilities": load_toml(
                    context.repo / "harness" / "config" / "surfaces.toml"
                ).get("surfaces", {}),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    }


def write_values(values: dict[Path, str], *, check: bool = False) -> list[str]:
    stale: list[str] = []
    for path, text in values.items():
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(str(path))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"WROTE {path}")
    return stale


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--runtime-out", type=Path)
    parser.add_argument("--machine")
    parser.add_argument("--home", type=Path)
    args = parser.parse_args(argv)
    static_values = expected()
    stale = write_values(static_values, check=args.check)
    wanted = {path for path in static_values if path.parent == CODEX_AGENTS}
    for path in sorted(CODEX_AGENTS.glob("*.toml")):
        if path in wanted:
            continue
        if args.check:
            stale.append(str(path))
        else:
            path.unlink()
            print(f"REMOVED {path}")
    if args.runtime_out:
        context = machine_context(args.machine, home=args.home)
        stale.extend(
            write_values(
                runtime_expected(args.runtime_out.resolve(), context), check=args.check
            )
        )
    if stale:
        print("STALE " + " ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
