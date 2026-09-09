#!/usr/bin/env python3
"""Read-only 0.9.0 / protocol 22 surface harvest. Contract lookup is --help only."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill")
OUT = BASE / "research/probes-0.9.0"
CLI = OUT / "cli"
SOCKDIR = OUT / "socket"
SCHEMA_DIR = OUT / "schema"
DOCS = OUT / "docs"
for p in (CLI, SOCKDIR, SCHEMA_DIR, DOCS):
    p.mkdir(parents=True, exist_ok=True)

SOCK = os.environ.get("HERDR_SOCKET_PATH", "~/.config/herdr/herdr.sock")
ORCH_PANE = os.environ.get("HERDR_PANE_ID", "w8T:pK")
FORBIDDEN_CLI = {
    ("server", "stop"),
    ("server", "reload-config"),
    ("server", "update-agent-manifests"),
    ("server", "reload-agent-manifests"),
    ("server", "live-handoff"),
    ("update",),
    ("session", "stop"),
    ("integration", "install"),
    ("integration", "uninstall"),
    ("workspace", "close"),
    ("workspace", "create"),
    ("machine", "add"),
    ("machine", "remove"),
    ("machine", "connect"),
    ("pane", "zoom"),
    ("pane", "close"),
    ("tab", "close"),
}


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, (dict, list)):
        path.write_text(json.dumps(obj, indent=2, default=str) + "\n")
    else:
        path.write_text(str(obj))
    return path


def run(args, timeout=30):
    if args and args[-1] != "--help":
        key = tuple(args[:2]) if len(args) >= 2 else tuple(args[:1])
        if key in FORBIDDEN_CLI or tuple(args[:1]) in FORBIDDEN_CLI:
            raise RuntimeError(f"refusing forbidden CLI {args}")
    t0 = time.perf_counter()
    p = subprocess.run(["herdr", *args], capture_output=True, text=True, timeout=timeout)
    return {
        "args": args,
        "exit": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "dt_s": round(time.perf_counter() - t0, 4),
    }


def sock_call(method, params, timeout=8):
    if method in {
        "server.stop",
        "server.live_handoff",
        "server.reload_config",
        "server.reload_agent_manifests",
        "integration.install",
        "integration.uninstall",
        "workspace.close",
        "workspace.create",
        "command.invoke",
    }:
        raise RuntimeError(f"refusing forbidden method {method}")
    t0 = time.perf_counter()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect(SOCK)
    req = {"id": f"{method}:{int(time.time()*1000)}", "method": method, "params": params}
    s.sendall((json.dumps(req) + "\n").encode())
    buf = b""
    while b"\n" not in buf:
        chunk = s.recv(1 << 20)
        if not chunk:
            break
        buf += chunk
    s.close()
    line = buf.split(b"\n", 1)[0]
    try:
        body = json.loads(line.decode())
    except Exception as e:
        body = {"_raw": line.decode(errors="replace"), "_parse_error": str(e)}
    return {"method": method, "params": params, "dt_s": round(time.perf_counter() - t0, 4), "response": body}


def schema_methods(path: Path):
    d = json.loads(path.read_text())
    names = []
    for item in d["schemas"]["request"]["oneOf"]:
        m = (item.get("properties") or {}).get("method") or {}
        if "const" in m:
            names.append(m["const"])
    return names, d.get("protocol")


def parse_commands(help_text: str):
    names = []
    in_cmds = False
    for line in help_text.splitlines():
        if line.startswith("Commands:"):
            in_cmds = True
            continue
        if in_cmds:
            if not line.strip():
                if names:
                    break
                continue
            if line.startswith("Arguments:") or line.startswith("Options:") or line.startswith("Usage:"):
                break
            m = re.match(r"  ([a-z][a-z0-9-]*)\b", line)
            if m:
                names.append(m.group(1))
            elif line.startswith("  ") and not line.startswith("    "):
                continue
            elif not line.startswith(" "):
                break
    return names


def help_cmd(parts):
    args = list(parts) + ["--help"]
    rec = run(args)
    slug = "-".join(parts) if parts else "herdr"
    dump(CLI / f"{slug}-help.txt", rec["stdout"] + (("\n---stderr---\n" + rec["stderr"]) if rec["stderr"] else ""))
    rec["_slug"] = slug
    rec["_commands"] = parse_commands(rec["stdout"])
    rec["_has_no_session"] = "--no-session" in (rec["stdout"] or "")
    rec["_mentions_group"] = "--group" in (rec["stdout"] or "")
    return rec


def main():
    summary = {
        "when": datetime.now(timezone.utc).isoformat(),
        "herdr": "0.9.0",
        "protocol_expected": 22,
        "orch_pane": ORCH_PANE,
    }

    ver = subprocess.run(["herdr", "--version"], capture_output=True, text=True)
    dump(CLI / "version.txt", ver.stdout + ver.stderr)
    summary["version"] = (ver.stdout or ver.stderr).strip()

    status = run(["status", "--json"])
    dump(CLI / "herdr-status.json", status)
    try:
        summary["status_json"] = json.loads(status["stdout"])
    except Exception:
        summary["status_json"] = None

    grok_v = subprocess.run(["grok", "--version"], capture_output=True, text=True)
    dump(CLI / "grok-version.txt", grok_v.stdout + grok_v.stderr)
    claude_v = subprocess.run(["claude", "--version"], capture_output=True, text=True)
    dump(CLI / "claude-version.txt", claude_v.stdout + claude_v.stderr)
    grok_help = subprocess.run(["grok", "--help"], capture_output=True, text=True)
    dump(CLI / "grok-help.txt", grok_help.stdout + (("\n---stderr---\n" + grok_help.stderr) if grok_help.stderr else ""))
    inspect = subprocess.run(["grok", "inspect"], capture_output=True, text=True, cwd=str(OUT))
    dump(CLI / "grok-inspect-bare.txt", inspect.stdout + (("\n---stderr---\n" + inspect.stderr) if inspect.stderr else ""))
    summary["grok_version"] = (grok_v.stdout or grok_v.stderr).strip()
    summary["claude_version"] = (claude_v.stdout or claude_v.stderr).strip()
    summary["grok_help_has_json_schema"] = "--json-schema" in (grok_help.stdout or "")
    summary["grok_help_has_no_subagents"] = "--no-subagents" in (grok_help.stdout or "")
    summary["grok_help_has_permission_mode"] = "--permission-mode" in (grok_help.stdout or "")

    skill = subprocess.run(["herdr", "--skill"], capture_output=True, text=True)
    dump(DOCS / "herdr-skill-0.9.0.live.txt", skill.stdout)
    summary["skill_bytes"] = len(skill.stdout)
    summary["skill_exit"] = skill.returncode

    root = help_cmd([])
    summary["root_has_no_session"] = root["_has_no_session"]
    groups = [
        "agent",
        "pane",
        "tab",
        "workspace",
        "worktree",
        "session",
        "integration",
        "config",
        "channel",
        "notification",
        "server",
        "api",
        "plugin",
        "terminal",
        "status",
        "completion",
        "machine",
    ]
    extra = [c for c in root["_commands"] if c not in groups]
    groups = groups + extra
    summary["root_commands"] = root["_commands"]
    summary["extra_root_commands"] = extra

    group_helps = {}
    leaves = []
    for g in groups:
        rec = help_cmd([g])
        group_helps[g] = {
            "exit": rec["exit"],
            "commands": rec["_commands"],
            "stdout_len": len(rec["stdout"]),
            "has_no_session": rec["_has_no_session"],
            "mentions_group": rec["_mentions_group"],
        }
        for leaf in rec["_commands"]:
            lrec = help_cmd([g, leaf])
            nested = lrec["_commands"]
            leaves.append(
                {
                    "path": [g, leaf],
                    "exit": lrec["exit"],
                    "nested": nested,
                    "help_head": lrec["stdout"][:500],
                    "has_no_session": lrec["_has_no_session"],
                    "mentions_group": lrec["_mentions_group"],
                }
            )
            for n in nested:
                nrec = help_cmd([g, leaf, n])
                leaves.append(
                    {
                        "path": [g, leaf, n],
                        "exit": nrec["exit"],
                        "nested": nrec["_commands"],
                        "help_head": nrec["stdout"][:500],
                        "has_no_session": nrec["_has_no_session"],
                        "mentions_group": nrec["_mentions_group"],
                    }
                )

    for extra_help in (["api", "schema"], ["api", "snapshot"]):
        try:
            help_cmd(extra_help)
        except Exception as e:
            leaves.append({"path": extra_help, "error": str(e)})

    dump(SCHEMA_DIR / "cli-groups.json", group_helps)
    dump(SCHEMA_DIR / "cli-leaves.json", leaves)

    m17, p17 = schema_methods(BASE / "research/herdr-schema.json")
    m20, p20 = schema_methods(BASE / "research/herdr-schema-0.8.2.json")
    m22, p22 = schema_methods(BASE / "research/herdr-schema-0.9.0.json")
    dump(
        SCHEMA_DIR / "methods-catalog.json",
        {
            "protocol_17_n": len(m17),
            "protocol_20_n": len(m20),
            "protocol_22_n": len(m22),
            "protocol_17": p17,
            "protocol_20": p20,
            "protocol_22": p22,
            "methods_22": m22,
            "added_20_to_22": sorted(set(m22) - set(m20)),
            "removed_20_to_22": sorted(set(m20) - set(m22)),
            "added_17_to_22": sorted(set(m22) - set(m17)),
        },
    )

    ping = sock_call("ping", {})
    dump(SOCKDIR / "ping.json", ping)
    bad = sock_call("does.not.exist", {})
    dump(SOCKDIR / "bad-method.json", bad)
    msg = ((bad.get("response") or {}).get("error") or {}).get("message") or ""
    live_methods = re.findall(r"`([^`]+)`", msg)
    if live_methods and live_methods[0] == "does.not.exist":
        live_methods = live_methods[1:]
    dump(
        SOCKDIR / "method-diff.json",
        {
            "schema_n": len(m22),
            "server_n": len(live_methods),
            "schema_methods": m22,
            "server_methods": live_methods,
            "server_not_in_schema": sorted(set(live_methods) - set(m22)),
            "schema_not_in_server": sorted(set(m22) - set(live_methods)),
        },
    )

    integ = run(["integration", "status"])
    dump(CLI / "integration-status.txt", integ["stdout"] + integ["stderr"])
    dump(CLI / "integration-status.json", integ)
    integ_list = run(["integration", "list"])
    dump(CLI / "integration-list.txt", integ_list["stdout"] + integ_list["stderr"])
    dump(CLI / "integration-list.json", integ_list)

    manifests = run(["server", "agent-manifests"])
    dump(CLI / "server-agent-manifests.json", manifests)

    ev = {
        "subscribe_dotted_status": sock_call(
            "events.subscribe",
            {"subscriptions": [{"type": "pane.agent_status_changed", "pane_id": ORCH_PANE}]},
        ),
        "subscribe_underscored_status": sock_call(
            "events.subscribe",
            {"subscriptions": [{"type": "pane_agent_status_changed", "pane_id": ORCH_PANE}]},
        ),
        "subscribe_dotted_reordered": sock_call(
            "events.subscribe", {"subscriptions": [{"type": "workspace.reordered"}]}
        ),
        "subscribe_underscored_reordered": sock_call(
            "events.subscribe", {"subscriptions": [{"type": "workspace_reordered"}]}
        ),
        "wait_underscored_idle_self": sock_call(
            "events.wait",
            {
                "timeout_ms": 400,
                "match_event": {
                    "event": "pane_agent_status_changed",
                    "pane_id": ORCH_PANE,
                    "agent_status": "working",
                },
            },
            timeout=3,
        ),
        "wait_dotted_idle_self": sock_call(
            "events.wait",
            {
                "timeout_ms": 400,
                "match_event": {
                    "event": "pane.agent_status_changed",
                    "pane_id": ORCH_PANE,
                    "agent_status": "working",
                },
            },
            timeout=3,
        ),
    }
    dump(SOCKDIR / "events-name-form.json", ev)

    dump(SOCKDIR / "plugin-list.json", sock_call("plugin.list", {}))
    dump(SOCKDIR / "integration-list.json", sock_call("integration.list", {}))

    # CLI vs socket gap: map known CLI leaves to schema methods by naming convention
    def cli_to_method(path):
        return ".".join(p.replace("-", "_") for p in path)

    schema_set = set(m22)
    live_set = set(live_methods)
    cli_methods = []
    for leaf in leaves:
        path = leaf.get("path") or []
        if not path:
            continue
        method = cli_to_method(path)
        cli_methods.append(
            {
                "path": path,
                "guessed_method": method,
                "in_schema": method in schema_set,
                "in_server": method in live_set,
            }
        )
    guessed = {c["guessed_method"] for c in cli_methods}
    dump(
        SCHEMA_DIR / "cli-socket-gap.json",
        {
            "cli_leaf_count": len(leaves),
            "schema_not_guessed_from_cli": sorted(schema_set - guessed),
            "cli_guess_not_in_schema": sorted(guessed - schema_set),
            "live_not_in_schema": sorted(live_set - schema_set),
            "rows": cli_methods,
        },
    )

    summary["groups"] = {k: v["commands"] for k, v in group_helps.items()}
    summary["leaf_count"] = len(leaves)
    summary["schema_n"] = len(m22)
    summary["server_n"] = len(live_methods)
    summary["added_20_to_22"] = sorted(set(m22) - set(m20))
    summary["removed_20_to_22"] = sorted(set(m20) - set(m22))
    summary["live_not_in_schema"] = sorted(set(live_methods) - set(m22))
    dump(OUT / "harvest-summary.json", summary)
    print("HARVEST_DONE")
    print(
        json.dumps(
            {
                "leaf_count": len(leaves),
                "schema_n": len(m22),
                "server_n": len(live_methods),
                "added_20_to_22": sorted(set(m22) - set(m20)),
                "removed_20_to_22": sorted(set(m20) - set(m22)),
                "live_not_in_schema": sorted(set(live_methods) - set(m22)),
                "root_has_no_session": root["_has_no_session"],
                "root_commands": root["_commands"],
                "pane_commands": group_helps.get("pane", {}).get("commands"),
                "machine_commands": group_helps.get("machine", {}).get("commands"),
                "integration_commands": group_helps.get("integration", {}).get("commands"),
                "workspace_commands": group_helps.get("workspace", {}).get("commands"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
