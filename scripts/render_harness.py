#!/usr/bin/env python3
"""Render portable Claude and Codex surfaces from canonical harness config."""

from __future__ import annotations

import argparse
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
# Claude's own UI rewrites these whenever the owner clicks; permissions.allow
# grows on every "always allow" and enabledPlugins flips on every plugin
# toggle. Declaring one would put the harness in a tug-of-war with the UI that
# it cannot win, and losing it means discarding a choice the owner made by hand.
UI_OWNED_SETTINGS_KEYS = frozenset(
    {"permissions", "theme", "effortLevel", "model", "skillOverrides", "enabledPlugins"}
)
# Not UI-written, and not declarable either: hooks.toml owns this key through
# merge_hooks, which keeps foreign groups by their missing marker. Install runs
# merge_settings on that output, and a declared key is taken whole, so a [hooks]
# line here would erase the merged tree rather than add to it.
HOOKS_SETTINGS_KEY = "hooks"
ENV_REFERENCE = re.compile(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}")
# A claude agent's model tier maps onto codex-ops' one pin, read from its
# client rather than restated here: a copy of the pair drifted to a model the
# catalogue no longer lists. Both tiers get the same pair because the owner
# settled one model and one effort for codex exec dispatches
# (d-ah-20261119-175814; d-ah-20261119-181603; d-ah-20261203-003916 takes the
# workflow roles off the pin; d-ah-20261203-135445, partly superseded
# by d-ah-20261203-224914, leaves four).
sys.path.insert(0, str(ROOT / "skills" / "codex-ops" / "scripts"))
import client as codex_client  # noqa: E402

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
            f"unknown or missing agent model {declared_model!r}: {path}; "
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


def hook_invocation(spec: dict[str, Any], context: RenderContext) -> list[str]:
    """Shell tokens that run the hook, ahead of its per-event arguments.

    A `script` is owned by this repo, so it is resolved and checked here, then
    run under the machine's interpreter. An `external_script` belongs to some
    other project, so it is invoked directly and left in `$HOME` form rather
    than resolved. Two reasons not to resolve it: the path need not exist on
    every machine, and probe only inspects command tokens that name $HOME or
    carry a script suffix, so an interpreter-less absolute path would silently
    escape the dependency check that catches it going missing.
    """
    hook_id = spec["id"]
    if ("script" in spec) == ("external_script" in spec):
        raise ValueError(f"hook {hook_id} needs exactly one of script, external_script")
    if "script" in spec:
        script = context.repo / spec["script"]
        if not script.is_file():
            raise ValueError(f"hook script missing: {script}")
        return [shlex.quote(context.values["python"]), shlex.quote(str(script))]
    external = str(spec["external_script"]).format_map(context.values)
    if '"' in external:
        raise ValueError(f"hook {hook_id} external_script may not contain a quote")
    return [f'"{external}"']


def hook_event_args(spec: dict[str, Any], event: str) -> list[str]:
    """Arguments for one event: `event_args` overrides the shared `args`.

    A spec that declares `event_args` must cover every event it registers for.
    Falling back to the shared list would otherwise hand a mode-taking hook no
    mode at all, which such a hook reads as its default rather than as an error.
    """
    event_args = spec.get("event_args")
    if event_args is None:
        return list(spec.get("args", []))
    declared = set(spec.get("claude_events", [])) | set(spec.get("codex_events", []))
    missing = declared - set(event_args)
    if missing:
        raise ValueError(f"hook {spec['id']} event_args missing {sorted(missing)}")
    return list(event_args[event])


def render_hooks(context: RenderContext) -> tuple[dict[str, Any], dict[str, Any]]:
    config = load_toml(context.repo / "harness" / "config" / "hooks.toml")
    if config.get("version") != 1 or contains_secret(config):
        raise ValueError("invalid or secret-bearing hooks config")
    outputs: dict[str, dict[str, list[dict[str, Any]]]] = {
        "claude": {},
        "codex": {},
    }
    capabilities = load_toml(context.repo / "harness" / "config" / "surfaces.toml")
    if capabilities.get("version") != 1:
        raise ValueError("invalid surface capability manifest")
    for spec in config.get("hooks", []):
        hook_id = spec["id"]
        invocation = hook_invocation(spec, context)
        for surface in outputs:
            for event in spec.get(f"{surface}_events", []):
                allowed = set(
                    capabilities.get("surfaces", {}).get(surface, {}).get("events", [])
                )
                if event not in allowed:
                    raise ValueError(
                        f"surface {surface} does not support hook event {event!r}"
                    )
                values = context.values | {"event": event, "surface": surface}
                args = [
                    shlex.quote(str(item).format_map(values))
                    for item in hook_event_args(spec, event)
                ]
                command = f"AGENT_HARNESS_HOOK={shlex.quote(hook_id)} " + " ".join(
                    [*invocation, *args]
                )
                hook: dict[str, Any] = {
                    "type": "command",
                    "command": command,
                    "timeout": spec.get("timeouts", {}).get(
                        event, spec.get("default_timeout", 5)
                    ),
                }
                if spec.get("asyncRewake"):
                    if surface != "claude":
                        raise ValueError("asyncRewake is supported only for Claude Code")
                    hook["asyncRewake"] = True
                if surface == "codex" and event in spec.get("status_messages", {}):
                    hook["statusMessage"] = spec["status_messages"][event]
                group: dict[str, Any] = {"hooks": [hook]}
                matcher = spec.get("matchers", {}).get(event)
                if matcher:
                    group = {"matcher": matcher, "hooks": [hook]}
                outputs[surface].setdefault(event, []).append(group)
    return {"hooks": outputs["claude"]}, {"hooks": outputs["codex"]}


def interpolate(value: Any, values: dict[str, str]) -> Any:
    if isinstance(value, str):
        return value.format_map(values)
    if isinstance(value, dict):
        return {key: interpolate(item, values) for key, item in value.items()}
    if isinstance(value, list):
        return [interpolate(item, values) for item in value]
    return value


def render_settings(context: RenderContext) -> dict[str, Any]:
    """Claude settings.json keys the harness owns outright, hooks aside.

    The keys are the ownership claim and the values are the desired content, so
    a declared key with an empty value claims the key and declares that it must
    carry nothing. That is `env`: the accident this detects was an injection
    into a key nothing owned, and a declaration that only listed the variables
    the harness wants would keep an injected one foreign, preserved, and silent.
    """
    config = load_toml(context.repo / "harness" / "config" / "settings.toml")
    if config.get("version") != 1 or contains_secret(config):
        raise ValueError("invalid or secret-bearing settings config")
    declared = {key: value for key, value in config.items() if key != "version"}
    forbidden = UI_OWNED_SETTINGS_KEYS & set(declared)
    if forbidden:
        raise ValueError(f"the Claude UI owns these settings keys: {sorted(forbidden)}")
    if HOOKS_SETTINGS_KEY in declared:
        raise ValueError(
            "hooks.toml owns the hooks key; declaring it here would delete the "
            "merged hook tree, including groups belonging to other projects"
        )
    # Emptiness is how a key says it must be absent, and merge_settings spells
    # that with falsiness: a falsy declared value pops the key rather than
    # setting it. So `false` and `0` cannot be declared at all ── they would
    # read as removal of the very key they meant to set, and the collision is
    # in the merge, not the syntax. A truthy scalar has no such ambiguity and
    # is taken as the whole value, exactly like a non-empty table.
    unsettable = [
        key
        for key, value in declared.items()
        if not isinstance(value, dict) and not value
    ]
    if unsettable:
        raise ValueError(
            "a falsy scalar cannot be declared, because merge_settings reads it "
            f"as removal of the key: {sorted(unsettable)}. Express the intent as "
            "an empty table if the key must be absent, or leave it undeclared."
        )
    return interpolate(declared, context.values)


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
    parser = argparse.ArgumentParser(description=__doc__)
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
