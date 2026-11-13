#!/usr/bin/env python3
"""Remainder of 0.8.2 live probes after live_probe.py died on the 500-char assert."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill")
OUT = BASE / "research/probes-0.8.2/live"
CREATED_PATH = BASE / "research/probes-0.8.2/created.json"
SOCK = os.environ.get("HERDR_SOCKET_PATH", "~/.config/herdr/herdr.sock")
WS = "w8T"
CWD = str(BASE / "research/probes-0.8.2")
RESTORE_TAB = "w8T:t1"
OUT.mkdir(parents=True, exist_ok=True)

FORBIDDEN_CLI = {
    ("server", "stop"),
    ("server", "reload-config"),
    ("server", "update-agent-manifests"),
    ("server", "reload-agent-manifests"),
    ("update",),
    ("session", "stop"),
    ("session", "delete"),
    ("workspace", "close"),
    ("workspace", "create"),
    ("integration", "install"),
    ("integration", "uninstall"),
}
FORBIDDEN_METHODS = {
    "server.stop",
    "server.live_handoff",
    "server.reload_config",
    "server.reload_agent_manifests",
    "integration.install",
    "integration.uninstall",
    "workspace.close",
    "workspace.create",
}

created = json.loads(CREATED_PATH.read_text()) if CREATED_PATH.exists() else {"tabs": [], "panes": [], "agents": []}


def save_created():
    CREATED_PATH.write_text(json.dumps(created, indent=2) + "\n")


def dump(name, obj):
    path = OUT / name
    path.write_text(json.dumps(obj, indent=2, default=str) + "\n")
    return path


def cli(args, timeout=60):
    if tuple(args[:2]) in FORBIDDEN_CLI or tuple(args[:1]) in FORBIDDEN_CLI:
        raise RuntimeError(f"refusing {args}")
    t0 = time.perf_counter()
    p = subprocess.run(["herdr", *args], capture_output=True, text=True, timeout=timeout)
    return {
        "args": args,
        "exit": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "dt_s": round(time.perf_counter() - t0, 4),
    }


def parse_json(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def err_code(rec):
    js = parse_json(rec.get("stdout")) or parse_json(rec.get("stderr")) or {}
    if isinstance(js, dict) and "error" in js:
        return (js["error"] or {}).get("code")
    return None


def sock_call(method, params, timeout=15):
    if method in FORBIDDEN_METHODS:
        raise RuntimeError(method)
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


def agent_get(target):
    g = cli(["agent", "get", target])
    js = parse_json(g["stdout"]) or {}
    ag = (js.get("result") or {}).get("agent") or {}
    return g, ag.get("agent_status"), ag.get("focused"), ag


def wait_until(target, states, timeout_ms=60000):
    args = ["agent", "wait", target]
    for s in states:
        args.extend(["--until", s])
    args.extend(["--timeout", str(timeout_ms)])
    return cli(args, timeout=timeout_ms / 1000 + 5)


def tab_create(label):
    rec = cli(
        ["tab", "create", "--workspace", WS, "--cwd", CWD, "--label", label, "--no-focus"]
    )
    js = parse_json(rec["stdout"]) or {}
    res = js.get("result", js)
    pane_id = (res.get("root_pane") or {}).get("pane_id")
    tab_id = (res.get("tab") or {}).get("tab_id")
    if tab_id:
        created.setdefault("tabs", []).append(tab_id)
    if pane_id:
        created.setdefault("panes", []).append(pane_id)
    save_created()
    return rec, pane_id, tab_id


def main():
    results = {"when": datetime.now(timezone.utc).isoformat(), "herdr": "0.8.2", "protocol": 20}

    # --- post-hoc: done persists; then focus a done pane ---
    g, st, focused, ag = agent_get("p082-g1")
    results["g1_before_focus"] = {
        "status": st,
        "focused": focused,
        "agent": ag,
        "explain": cli(["agent", "explain", "p082-g1", "--json"]),
    }
    # socket read for truncated while still done
    results["socket_read_g1"] = sock_call(
        "agent.read",
        {"target": "p082-g1", "source": "recent", "lines": 400},
        timeout=20,
    )
    t0 = time.perf_counter()
    focus = cli(["tab", "focus", "w8T:tB"])
    g2, st2, focused2, ag2 = agent_get("p082-g1")
    back = cli(["tab", "focus", RESTORE_TAB])
    g3, st3, focused3, ag3 = agent_get("p082-g1")
    results["focus_done_pane"] = {
        "focus_exit": focus["exit"],
        "focus_dt": focus["dt_s"],
        "status_during_focus": st2,
        "focused_flag_during": focused2,
        "restore_exit": back["exit"],
        "status_after_restore": st3,
        "focused_flag_after": focused3,
        "elapsed_s": round(time.perf_counter() - t0, 4),
        "explain_after": cli(["agent", "explain", "p082-g1", "--json"]),
    }
    dump("focus-done-pane.json", results["focus_done_pane"])
    dump("socket-read-g1.json", results["socket_read_g1"])

    # --- delivery n=3 on p082-g3 ---
    delivery = []
    dest = "p082-g3"
    wait_until(dest, ["idle", "done", "blocked"], 30000)
    for n in range(3):
        t1 = time.perf_counter()
        p = cli(
            ["agent", "prompt", dest, f"Reply with only the token PONG082_{n+1} and stop. Do not use tools."],
            timeout=20,
        )
        w = wait_until(dest, ["working"], 15000)
        g, st, _, ag = agent_get(dest)
        pjs = parse_json(p["stdout"]) or {}
        delivery.append(
            {
                "n": n + 1,
                "prompt_exit": p["exit"],
                "prompt_dt": p["dt_s"],
                "prompt_error": err_code(p),
                "prompt_status_in_result": ((pjs.get("result") or {}).get("agent") or {}).get("agent_status"),
                "wait_working_exit": w["exit"],
                "wait_working_dt": w["dt_s"],
                "wait_error": err_code(w),
                "get_status": st,
                "since_prompt_s": round(time.perf_counter() - t1, 4),
            }
        )
        wait_until(dest, ["idle", "done", "blocked"], 60000)
    results["delivery_n3"] = delivery

    payload = ("ALPHA082-" + ("x" * 491))
    payload = payload[:500]
    results["payload_len"] = len(payload)
    wait_until(dest, ["idle", "done", "blocked"], 30000)
    t1 = time.perf_counter()
    longp = (
        "Repeat back the first 20 and last 20 characters of the following payload, then stop. Payload:\n"
        + payload
    )
    p = cli(["agent", "prompt", dest, longp], timeout=30)
    w = wait_until(dest, ["working"], 15000)
    results["prompt_500"] = {
        "payload_len": len(payload),
        "prompt_len": len(longp),
        "prompt_exit": p["exit"],
        "prompt_dt": p["dt_s"],
        "prompt_error": err_code(p),
        "wait_working_exit": w["exit"],
        "wait_working_dt": w["dt_s"],
        "wait_error": err_code(w),
        "since_prompt_s": round(time.perf_counter() - t1, 4),
        "payload_head": payload[:20],
        "payload_tail": payload[-20:],
    }
    wait_until(dest, ["idle", "done", "blocked"], 90000)
    r = cli(["agent", "read", dest, "--source", "recent", "--lines", "120"])
    text = r["stdout"] or ""
    results["prompt_500"]["read_head"] = text[:1500]
    results["prompt_500"]["head_in_read"] = payload[:20] in text
    results["prompt_500"]["tail_in_read"] = payload[-20:] in text
    dump("delivery.json", {"delivery": delivery, "prompt_500": results["prompt_500"]})

    # --- wait on pane then close ---
    victim_name = "p082-gsplit"
    victim_tab = "w8T:tE"
    wait_rec = {}

    def _wait():
        wait_rec["t0"] = time.time()
        wait_rec["rec"] = cli(
            ["agent", "wait", victim_name, "--until", "working", "--timeout", "20000"],
            timeout=25,
        )
        wait_rec["ended"] = time.time()

    th = threading.Thread(target=_wait, daemon=True)
    t_wait0 = time.time()
    th.start()
    time.sleep(0.4)
    t_close0 = time.time()
    close_rec = cli(["tab", "close", victim_tab])
    th.join(timeout=22)
    close_wait = {
        "victim": victim_name,
        "tab": victim_tab,
        "close": {"exit": close_rec["exit"], "dt_s": close_rec["dt_s"], "error": err_code(close_rec), "stdout_head": (close_rec["stdout"] or "")[:400]},
        "close_dt_s": round(time.time() - t_close0, 4),
        "wait": wait_rec.get("rec"),
        "wait_error": err_code(wait_rec.get("rec") or {}),
        "wait_elapsed_s": round((wait_rec.get("ended") or time.time()) - t_wait0, 4),
    }
    results["wait_on_close"] = close_wait
    created["tabs"] = [t for t in created.get("tabs") or [] if t != victim_tab]
    save_created()
    dump("wait-on-close.json", close_wait)

    # --- agent_blocked via claude default permissions ---
    blocked = {}
    ctrec, cpane, ctab = tab_create("p082-claude-block")
    blocked["tab"] = {"pane": cpane, "tab": ctab, "exit": ctrec["exit"]}
    cname = "p082-claude1"
    cstart = cli(
        [
            "agent",
            "start",
            cname,
            "--kind",
            "claude",
            "--pane",
            cpane or "missing",
            "--timeout",
            "120000",
        ],
        timeout=130,
    )
    blocked["start"] = {
        "exit": cstart["exit"],
        "dt_s": cstart["dt_s"],
        "error_code": err_code(cstart),
        "stdout_head": (cstart["stdout"] or "")[:800],
        "stderr_head": (cstart["stderr"] or "")[:800],
    }
    if cstart["exit"] == 0:
        created.setdefault("agents", []).append({"name": cname, "pane_id": cpane, "tab_id": ctab})
        save_created()
        wait_until(cname, ["idle", "done", "blocked"], 90000)
        cprompt = (
            "Run this shell command exactly, using your Bash tool: echo HERDR_BLOCKED_PROBE_082. "
            "Do not skip the permission prompt. If you must ask, wait."
        )
        pr = cli(["agent", "prompt", cname, cprompt], timeout=20)
        blocked["first_prompt"] = {
            "exit": pr["exit"],
            "dt_s": pr["dt_s"],
            "error_code": err_code(pr),
            "stdout_head": (pr["stdout"] or "")[:600],
        }
        wblk = wait_until(cname, ["blocked"], 45000)
        blocked["wait_blocked"] = {
            "exit": wblk["exit"],
            "dt_s": wblk["dt_s"],
            "error_code": err_code(wblk),
            "stdout_head": (wblk["stdout"] or "")[:600],
        }
        _, st, _, _ = agent_get(cname)
        blocked["status_after_wait"] = st
        blocked["explain_blocked"] = cli(["agent", "explain", cname, "--json"])
        blocked["read_blocked"] = cli(["agent", "read", cname, "--source", "recent", "--lines", "80"])
        pr2 = cli(["agent", "prompt", cname, "this should be rejected with agent_blocked"], timeout=15)
        blocked["prompt_while_blocked"] = {
            "exit": pr2["exit"],
            "dt_s": pr2["dt_s"],
            "error_code": err_code(pr2),
            "stdout_head": (pr2["stdout"] or "")[:800],
            "stderr_head": (pr2["stderr"] or "")[:800],
        }
        sk = cli(["agent", "send-keys", cname, "esc"])
        blocked["send_esc"] = {"exit": sk["exit"], "dt_s": sk["dt_s"], "stdout_head": (sk["stdout"] or "")[:400]}
        widle = wait_until(cname, ["idle", "done"], 30000)
        blocked["wait_idle_after_deny"] = {
            "exit": widle["exit"],
            "dt_s": widle["dt_s"],
            "error_code": err_code(widle),
        }
        _, st2, _, _ = agent_get(cname)
        blocked["status_after_deny"] = st2
        if st2 == "blocked":
            cli(["agent", "send-keys", cname, "esc"])
            wait_until(cname, ["idle", "done", "blocked"], 15000)
            _, st2, _, _ = agent_get(cname)
            blocked["status_after_deny2"] = st2
    results["agent_blocked"] = blocked
    dump("agent-blocked.json", blocked)
    dump("continue-results.json", results)
    print("CONTINUE_DONE")
    print(
        json.dumps(
            {
                "g1_before": results["g1_before_focus"]["status"],
                "g1_after_focus": results["focus_done_pane"]["status_during_focus"],
                "g1_after_restore": results["focus_done_pane"]["status_after_restore"],
                "delivery": [(d["n"], d["prompt_exit"], d["wait_working_exit"], d["wait_working_dt"]) for d in delivery],
                "prompt_500_wait": results["prompt_500"]["wait_working_exit"],
                "wait_on_close": close_wait.get("wait_error"),
                "blocked_status": blocked.get("status_after_wait"),
                "prompt_while_blocked": (blocked.get("prompt_while_blocked") or {}).get("error_code"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
