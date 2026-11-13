#!/usr/bin/env python3
"""Live herdr 0.7.5 / protocol 17 probes. Never calls forbidden mutating leaves."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone

BASE = "~/harness/agent-harness/_dev/plan/herdr-api-skill"
OUT = os.path.join(BASE, "research/probes/live")
CREATED_PATH = os.path.join(BASE, "research/probes/created/created.json")
SOCK = os.environ.get("HERDR_SOCKET_PATH", "~/.config/herdr/herdr.sock")
WS = "w8T"
CWD = os.path.join(BASE, "research/probes")
FORBIDDEN_METHODS = {
    "server.stop",
    "server.live_handoff",
    "server.reload_config",
    "server.reload_agent_manifests",
}
FORBIDDEN_CLI_PREFIXES = (
    ("server", "stop"),
    ("server", "live-handoff"),
    ("server", "reload-config"),
    ("server", "update-agent-manifests"),
    ("server", "reload-agent-manifests"),
    ("update",),
    ("session", "stop"),
    ("session", "delete"),
    ("workspace", "close"),
    ("workspace", "create"),
)

os.makedirs(OUT, exist_ok=True)
os.makedirs(os.path.dirname(CREATED_PATH), exist_ok=True)

created = {"tabs": [], "panes": [], "agents": [], "started": datetime.now(timezone.utc).isoformat()}


def save_created():
    with open(CREATED_PATH, "w") as f:
        json.dump(created, f, indent=2)


def dump(name, obj):
    path = os.path.join(OUT, name)
    with open(path, "w") as f:
        if isinstance(obj, (dict, list)):
            json.dump(obj, f, indent=2, default=str)
        else:
            f.write(str(obj))
    return path


def cli(args, timeout=60, extra_env=None):
    # Hard stop: never invoke forbidden prefixes
    if tuple(args[:2]) in FORBIDDEN_CLI_PREFIXES or tuple(args[:1]) in FORBIDDEN_CLI_PREFIXES:
        raise RuntimeError(f"refusing forbidden CLI {args}")
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    t0 = time.perf_counter()
    p = subprocess.run(
        ["herdr", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    dt = time.perf_counter() - t0
    rec = {
        "args": args,
        "exit": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "dt_s": round(dt, 4),
    }
    return rec


def parse_json(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # sometimes JSON on stderr
        return None


def sock_call(method, params, timeout=8):
    if method in FORBIDDEN_METHODS:
        raise RuntimeError(f"refusing forbidden method {method}")
    t0 = time.perf_counter()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect(SOCK)
    req = {"id": method + ":" + str(int(time.time() * 1000)), "method": method, "params": params}
    s.sendall((json.dumps(req) + "\n").encode())
    buf = b""
    while b"\n" not in buf:
        chunk = s.recv(1 << 20)
        if not chunk:
            break
        buf += chunk
    s.close()
    dt = time.perf_counter() - t0
    line = buf.split(b"\n", 1)[0]
    try:
        body = json.loads(line.decode())
    except Exception as e:
        body = {"_raw": line.decode(errors="replace"), "_parse_error": str(e)}
    return {"method": method, "params": params, "dt_s": round(dt, 4), "response": body}


def sock_subscribe(subscriptions, wait_s=8, extra_requests=None):
    """Open events.subscribe, keep connection, collect lines."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(wait_s)
    s.connect(SOCK)
    req = {
        "id": "sub1",
        "method": "events.subscribe",
        "params": {"subscriptions": subscriptions},
    }
    s.sendall((json.dumps(req) + "\n").encode())
    lines = []
    deadline = time.time() + wait_s
    buf = b""
    extra_sent = False
    while time.time() < deadline:
        try:
            s.settimeout(max(0.1, deadline - time.time()))
            chunk = s.recv(1 << 20)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip():
                    try:
                        lines.append(json.loads(line.decode()))
                    except Exception:
                        lines.append({"_raw": line.decode(errors="replace")})
        except socket.timeout:
            if extra_requests and not extra_sent:
                extra_sent = True
                for r in extra_requests:
                    pass
            continue
        except Exception as e:
            lines.append({"_error": str(e)})
            break
    try:
        s.close()
    except Exception:
        pass
    return lines


results = {"when": datetime.now(timezone.utc).isoformat(), "herdr": "0.7.5", "protocol": 17, "workspace": WS}

# --- read-only socket/CLI ---
results["plugin_list"] = sock_call("plugin.list", {})
results["plugin_action_list"] = sock_call("plugin.action.list", {})
results["server_agent_manifests_cli"] = cli(["server", "agent-manifests"])
results["api_snapshot"] = cli(["api", "snapshot"], timeout=20)
results["layout_export_w8t_t2"] = sock_call("layout.export", {"tab_id": "w8T:t2"})
results["events_wait_empty"] = sock_call("events.wait", {"timeout_ms": 200}, timeout=3)

# subscribe form probes (dotted vs underscored)
results["subscribe_dotted"] = sock_call(
    "events.subscribe",
    {"subscriptions": [{"type": "pane.agent_status_changed", "pane_id": "w8T:p2"}]},
)
results["subscribe_underscored"] = sock_call(
    "events.subscribe",
    {"subscriptions": [{"type": "pane_agent_status_changed", "pane_id": "w8T:p2"}]},
)
results["subscribe_pane_created"] = sock_call(
    "events.subscribe",
    {"subscriptions": [{"type": "pane.created"}]},
)

# graphics / view / popup / window title on OUR later pane; first info against p2 is read-ish
results["graphics_info_p2"] = sock_call("pane.graphics.info", {"pane_id": "w8T:p2"})
results["graphics_stream_missing"] = sock_call("pane.graphics.stream", {})  # expect invalid_request
results["popup_close"] = sock_call("popup.close", {})
results["agent_view_clear"] = sock_call("agent.view.clear", {})

# --- create shell tab ---
tab_rec = cli(
    [
        "tab",
        "create",
        "--workspace",
        WS,
        "--cwd",
        CWD,
        "--label",
        "probe-shell",
        "--no-focus",
    ]
)
results["tab_create_shell"] = tab_rec
js = parse_json(tab_rec["stdout"]) or parse_json(tab_rec["stderr"])
shell_pane = None
shell_tab = None
if js:
    res = js.get("result", js)
    pane = res.get("root_pane") or res.get("pane") or {}
    tab = res.get("tab") or {}
    shell_pane = pane.get("pane_id")
    shell_tab = tab.get("tab_id")
    if shell_tab:
        created["tabs"].append(shell_tab)
    if shell_pane:
        created["panes"].append(shell_pane)
save_created()

if shell_pane:
    time.sleep(0.4)
    results["process_info_shell"] = cli(["pane", "process-info", "--pane", shell_pane])
    results["send_input_echo"] = sock_call(
        "pane.send_input",
        {"pane_id": shell_pane, "text": "echo SEND_INPUT_MARK_$$", "keys": ["enter"]},
    )
    time.sleep(0.3)
    results["pane_read_shell"] = cli(
        ["pane", "read", shell_pane, "--source", "recent", "--lines", "20"]
    )
    results["graphics_info_shell"] = sock_call("pane.graphics.info", {"pane_id": shell_pane})
    results["layout_export_shell"] = sock_call("layout.export", {"pane_id": shell_pane})
    # send_keys vs send_text vs send_input comparison
    results["send_text"] = cli(["pane", "send-text", shell_pane, "echo SEND_TEXT_MARK"])
    time.sleep(0.15)
    results["send_keys_enter"] = cli(["pane", "send-keys", shell_pane, "enter"])
    time.sleep(0.3)
    results["pane_read_after_text"] = cli(
        ["pane", "read", shell_pane, "--source", "recent", "--lines", "30"]
    )

# layout.apply: create a fresh 2-pane tab (no tab_id so we do not replace existing)
layout_tree = {
    "type": "split",
    "direction": "right",
    "ratio": 0.5,
    "first": {"type": "pane", "label": "probe-layout-a", "cwd": CWD},
    "second": {"type": "pane", "label": "probe-layout-b", "cwd": CWD},
}
results["layout_apply"] = sock_call(
    "layout.apply",
    {"workspace_id": WS, "tab_label": "probe-layout", "focus": False, "root": layout_tree},
)
lay = results["layout_apply"]["response"]
lay_tab = None
lay_panes = []
if isinstance(lay, dict):
    r = lay.get("result") or {}
    # hunt tab_id / pane ids
    def walk(o, acc):
        if isinstance(o, dict):
            if "tab_id" in o and o["tab_id"] not in acc["tabs"]:
                acc["tabs"].append(o["tab_id"])
            if "pane_id" in o and o["pane_id"] not in acc["panes"]:
                acc["panes"].append(o["pane_id"])
            for v in o.values():
                walk(v, acc)
        elif isinstance(o, list):
            for v in o:
                walk(v, acc)

    acc = {"tabs": [], "panes": []}
    walk(r, acc)
    for t in acc["tabs"]:
        if t not in created["tabs"]:
            created["tabs"].append(t)
            lay_tab = t
    for p in acc["panes"]:
        if p not in created["panes"]:
            created["panes"].append(p)
            lay_panes.append(p)
save_created()
if lay_tab:
    results["layout_export_applied"] = sock_call("layout.export", {"tab_id": lay_tab})
    results["layout_set_split_ratio"] = sock_call(
        "layout.set_split_ratio", {"tab_id": lay_tab, "path": [], "ratio": 0.6}
    )

# --- spawn-retry n=3 ---
spawn_rows = []
kept_agents = []  # keep first two grok panes
for i in range(3):
    name = f"probe-g{i+1}"
    rec = cli(
        [
            "tab",
            "create",
            "--workspace",
            WS,
            "--cwd",
            CWD,
            "--label",
            f"probe-grok-{i+1}",
            "--no-focus",
            "--env",
            "GROK_CLAUDE_SKILLS_ENABLED=false",
            "--env",
            "GROK_CLAUDE_RULES_ENABLED=false",
            "--env",
            "GROK_CLAUDE_AGENTS_ENABLED=false",
            "--env",
            "GROK_CLAUDE_MCPS_ENABLED=false",
            "--env",
            "GROK_CLAUDE_HOOKS_ENABLED=false",
        ]
    )
    js = parse_json(rec["stdout"]) or parse_json(rec["stderr"])
    pane_id = None
    tab_id = None
    if js:
        res = js.get("result", js)
        pane_id = (res.get("root_pane") or {}).get("pane_id")
        tab_id = (res.get("tab") or {}).get("tab_id")
    if tab_id:
        created["tabs"].append(tab_id)
    if pane_id:
        created["panes"].append(pane_id)
    save_created()
    attempts = []
    started = False
    t_split = time.perf_counter()
    for attempt in range(1, 9):
        delay_ms = 0 if attempt == 1 else 150
        if attempt > 1:
            time.sleep(0.15)
        t_try = time.perf_counter()
        start = cli(
            [
                "agent",
                "start",
                name,
                "--kind",
                "grok",
                "--pane",
                pane_id or "missing",
                "--timeout",
                "120000",
                "--",
                "-m",
                "grok-4.7",
                "--effort",
                "high",
                "--always-approve",
                "--disallowed-tools",
                "Agent",
                "--deny",
                "Bash(herdr server *)",
                "--deny",
                "Bash(herdr update*)",
                "--deny",
                "Bash(herdr session stop*)",
                "--deny",
                "Bash(herdr workspace close*)",
                "--deny",
                "Bash(herdr pane zoom*)",
                "--deny",
                "Bash(herdr pane close*)",
                "--deny",
                "Bash(herdr tab close*)",
            ],
            timeout=130,
        )
        dt = time.perf_counter() - t_try
        since_create = time.perf_counter() - t_split
        pi = cli(["pane", "process-info", "--pane", pane_id]) if pane_id else {}
        err = parse_json(start["stdout"]) or parse_json(start["stderr"]) or {}
        code = None
        if isinstance(err, dict) and "error" in err:
            code = err["error"].get("code")
        attempts.append(
            {
                "attempt": attempt,
                "dt_s": round(dt, 4),
                "since_create_s": round(since_create, 4),
                "exit": start["exit"],
                "error_code": code,
                "stdout_head": (start["stdout"] or "")[:800],
                "stderr_head": (start["stderr"] or "")[:800],
                "process_info": pi,
            }
        )
        if start["exit"] == 0:
            started = True
            created["agents"].append({"name": name, "pane_id": pane_id, "tab_id": tab_id})
            save_created()
            break
        # occupied vs not-ready
        pi_txt = (pi.get("stdout") or "") + (pi.get("stderr") or "")
        if "grok" in pi_txt and "path_helper" not in pi_txt:
            break
    spawn_rows.append(
        {
            "name": name,
            "pane_id": pane_id,
            "tab_id": tab_id,
            "started": started,
            "attempts": attempts,
            "tab_create": rec,
        }
    )
    if started:
        kept_agents.append({"name": name, "pane_id": pane_id, "tab_id": tab_id, "index": i})
results["spawn_retry"] = spawn_rows
dump("spawn-retry.json", spawn_rows)

# Keep first two successful groks; close extra grok panes (not tabs of failures without agents)
# Closing pane of extra successful grok to limit cost.
if len(kept_agents) > 2:
    extra = kept_agents[2:]
    kept_agents = kept_agents[:2]
    for ex in extra:
        # pane close on pane WE created
        results.setdefault("closed_extra", []).append(
            cli(["pane", "close", ex["pane_id"]])
        )

dump("phase-pre-prompt.json", {k: results[k] for k in results if k != "api_snapshot"})
# snapshot is huge; save separately
if results.get("api_snapshot"):
    dump("api-snapshot.json", results["api_snapshot"])

# --- prompt / wait / file on first kept grok ---
if kept_agents:
    a = kept_agents[0]
    target = a["name"]
    report = os.path.join(OUT, "grok-rpt-result.md")
    tmp_should_not_exist_final = report
    prompt = (
        "You are a herdr probe worker inside a pane. "
        "Do not run herdr server, update, session stop, workspace close, pane zoom, pane close, or tab close. "
        f"Write the file {report} atomically: full bytes to {report}.tmp in the same directory, then os.replace onto {report}. "
        "The file existing is your completion signal. "
        "The file must contain: HERDR_PANE_ID, HERDR_TAB_ID, HERDR_WORKSPACE_ID from your environment; "
        "the string PROBE_OK_GROK_RPT; and lines PROBE_LINE_01 through PROBE_LINE_20. "
        "Do nothing else. Do not spawn subagents. Last act is the atomic write."
    )
    # delivery check
    t0 = time.perf_counter()
    pr = cli(["agent", "prompt", target, prompt], timeout=30)
    results["prompt1"] = pr
    w_working = cli(
        ["agent", "wait", target, "--until", "working", "--timeout", "15000"],
        timeout=20,
    )
    results["wait_working1"] = w_working
    results["prompt1_to_working_s"] = round(time.perf_counter() - t0, 4)
    results["get_after_prompt1"] = cli(["agent", "get", target])
    results["explain_after_prompt1"] = cli(["agent", "explain", target, "--json"])

    # wait for file, also sample status
    deadline = time.time() + 180
    samples = []
    while time.time() < deadline:
        g = cli(["agent", "get", target])
        gj = parse_json(g["stdout"]) or {}
        st = None
        try:
            st = gj["result"]["agent"]["agent_status"]
        except Exception:
            pass
        samples.append({"t": round(time.time(), 3), "status": st, "file": os.path.isfile(report)})
        if os.path.isfile(report):
            break
        if st == "blocked":
            break
        time.sleep(0.5)
    results["file_wait_samples"] = samples
    results["file_exists"] = os.path.isfile(report)
    results["get_at_file"] = cli(["agent", "get", target])
    results["explain_at_file"] = cli(["agent", "explain", target, "--json"])
    w_term = cli(
        [
            "agent",
            "wait",
            target,
            "--until",
            "idle",
            "--until",
            "blocked",
            "--until",
            "done",
            "--timeout",
            "60000",
        ],
        timeout=70,
    )
    results["wait_terminal"] = w_term
    results["get_after_terminal_wait"] = cli(["agent", "get", target])
    results["explain_after_terminal_wait"] = cli(["agent", "explain", target, "--json"])
    results["read_recent"] = cli(["agent", "read", target, "--source", "recent", "--lines", "40"])
    results["read_detection"] = cli(["pane", "read", a["pane_id"], "--source", "detection", "--lines", "20"])
    results["scroll"] = cli(["pane", "get", a["pane_id"]])

    # n=3 delivery prompts on second agent if present, else same after idle
    dest = kept_agents[1] if len(kept_agents) > 1 else a
    delivery = []
    for n in range(3):
        # wait until not working
        cli(
            [
                "agent",
                "wait",
                dest["name"],
                "--until",
                "idle",
                "--until",
                "done",
                "--until",
                "blocked",
                "--timeout",
                "90000",
            ],
            timeout=95,
        )
        t1 = time.perf_counter()
        p = cli(["agent", "prompt", dest["name"], f"Reply with only the token PONG{n+1} and stop. Do not use tools."], timeout=20)
        w = cli(["agent", "wait", dest["name"], "--until", "working", "--timeout", "15000"], timeout=20)
        g = cli(["agent", "get", dest["name"]])
        delivery.append(
            {
                "n": n + 1,
                "prompt_exit": p["exit"],
                "prompt_dt": p["dt_s"],
                "prompt_stdout_head": (p["stdout"] or "")[:600],
                "wait_working": w,
                "get": g,
                "since_prompt_s": round(time.perf_counter() - t1, 4),
            }
        )
        time.sleep(0.2)
    results["delivery_n3"] = delivery

# socket agent.start vs CLI: use leftover shell pane if still a shell (layout pane)
# skip if risky

dump("live-results.json", {k: v for k, v in results.items() if k != "api_snapshot"})
dump("created-final.json", created)
print("LIVE_PROBE_DONE")
print(json.dumps({"created": created, "file_exists": results.get("file_exists"), "spawned": len(spawn_rows)}, indent=2))
