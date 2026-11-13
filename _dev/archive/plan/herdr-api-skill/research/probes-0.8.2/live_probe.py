#!/usr/bin/env python3
"""Live herdr 0.8.2 / protocol 20 probes. Never calls forbidden mutating leaves."""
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
ORCH_PANE = os.environ.get("HERDR_PANE_ID", "w8T:pB")
RESTORE_TAB = "w8T:t1"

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
FORBIDDEN_CLI_PREFIXES = {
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
    ("integration", "install"),
    ("integration", "uninstall"),
}

OUT.mkdir(parents=True, exist_ok=True)
created = {
    "tabs": [],
    "panes": [],
    "agents": [],
    "started": datetime.now(timezone.utc).isoformat(),
    "herdr": "0.8.2",
    "protocol": 20,
}


def save_created():
    CREATED_PATH.write_text(json.dumps(created, indent=2) + "\n")


def dump(name, obj):
    path = OUT / name
    if isinstance(obj, (dict, list)):
        path.write_text(json.dumps(obj, indent=2, default=str) + "\n")
    else:
        path.write_text(str(obj))
    return path


def cli(args, timeout=60):
    if tuple(args[:2]) in FORBIDDEN_CLI_PREFIXES or tuple(args[:1]) in FORBIDDEN_CLI_PREFIXES:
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


def sock_call(method, params, timeout=8):
    if method in FORBIDDEN_METHODS:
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


def agent_status(target):
    g = cli(["agent", "get", target])
    js = parse_json(g["stdout"]) or {}
    st = None
    ir = None
    try:
        ag = (js.get("result") or {}).get("agent") or {}
        st = ag.get("agent_status")
        ir = ag.get("interactive_ready")
    except Exception:
        pass
    return g, st, ir


def explain(target):
    return cli(["agent", "explain", target, "--json"])


def grok_deny_args():
    return [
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
        "Bash(herdr workspace create*)",
        "--deny",
        "Bash(herdr pane zoom*)",
        "--deny",
        "Bash(herdr pane close*)",
        "--deny",
        "Bash(herdr tab close*)",
        "--deny",
        "Bash(herdr integration *)",
    ]


GROK_TAB_ENV = [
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


def tab_create(label):
    rec = cli(
        [
            "tab",
            "create",
            "--workspace",
            WS,
            "--cwd",
            CWD,
            "--label",
            label,
            "--no-focus",
            *GROK_TAB_ENV,
        ]
    )
    js = parse_json(rec["stdout"]) or parse_json(rec["stderr"]) or {}
    res = js.get("result", js)
    pane_id = (res.get("root_pane") or {}).get("pane_id")
    tab_id = (res.get("tab") or {}).get("tab_id")
    if tab_id:
        created["tabs"].append(tab_id)
    if pane_id:
        created["panes"].append(pane_id)
    save_created()
    return rec, pane_id, tab_id


def start_grok(name, pane_id, timeout=120):
    return cli(
        [
            "agent",
            "start",
            name,
            "--kind",
            "grok",
            "--pane",
            pane_id,
            "--timeout",
            str(timeout * 1000),
            "--",
            *grok_deny_args(),
        ],
        timeout=timeout + 10,
    )


def wait_until(target, states, timeout_ms=60000):
    args = ["agent", "wait", target]
    for s in states:
        args.extend(["--until", s])
    args.extend(["--timeout", str(timeout_ms)])
    return cli(args, timeout=timeout_ms / 1000 + 5)


def close_tab(tab_id):
    if tab_id in ("w8T:t1", "w8T:tA") or not tab_id:
        return {"skipped": tab_id}
    rec = cli(["tab", "close", tab_id])
    return rec


def sample_turn(target, report_path, duration_s=60, interval=0.5, focus_at_s=None, focus_tab=None):
    """Sample get+explain every interval from now for duration_s."""
    samples = []
    t0 = time.time()
    focused = False
    restore = None
    while time.time() - t0 < duration_s:
        g, st, ir = agent_status(target)
        ex = explain(target)
        exj = parse_json(ex["stdout"]) or {}
        rule = None
        try:
            rule = ((exj.get("result") or {}).get("explain") or {}).get("matched_rule")
            if rule is None:
                rule = (exj.get("result") or {}).get("matched_rule")
        except Exception:
            pass
        elapsed = round(time.time() - t0, 3)
        row = {
            "t_s": elapsed,
            "status": st,
            "interactive_ready": ir,
            "matched_rule": rule,
            "file": os.path.isfile(report_path) if report_path else None,
            "get_exit": g["exit"],
            "explain_exit": ex["exit"],
        }
        samples.append(row)
        if focus_at_s is not None and not focused and elapsed >= focus_at_s and focus_tab:
            restore = cli(["tab", "focus", focus_tab])
            # restore operator tab immediately
            back = cli(["tab", "focus", RESTORE_TAB])
            row["did_focus"] = True
            row["focus_rec_exit"] = restore["exit"]
            row["restore_rec_exit"] = back["exit"]
            focused = True
        time.sleep(interval)
    return samples


MARKER_LINES = [f"MARK082_{i:02d}" for i in range(1, 41)]


def turn_prompt(report_path, tag):
    lines = "\n".join(MARKER_LINES)
    return (
        "You are a herdr 0.8.2 probe worker. "
        "Do not run herdr server, update, session stop, workspace close/create, pane zoom/close, tab close, or integration install. "
        f"Write the file {report_path} atomically: full bytes to {report_path}.tmp in the same directory, then os.replace onto {report_path}. "
        "The file existing is your completion signal. "
        "In the file include: HERDR_PANE_ID, HERDR_TAB_ID, HERDR_WORKSPACE_ID; "
        f"the string PROBE_OK_{tag}; and these 40 marker lines exactly, one per line:\n"
        f"{lines}\n"
        "Also print those same 40 marker lines in your visible reply so the TUI shows them. "
        "Do nothing else. Do not spawn subagents. Last act is the atomic write."
    )


def versions_row():
    g, st, ir = agent_status("herdr-orch2") if False else (None, None, None)
    manifests = cli(["server", "agent-manifests"])
    return {
        "herdr": "0.8.2",
        "protocol": 20,
        "manifests_head": ((manifests.get("stdout") or "")[:1500]),
        "when": datetime.now(timezone.utc).isoformat(),
    }


def main():
    results = {
        "when": datetime.now(timezone.utc).isoformat(),
        "herdr": "0.8.2",
        "protocol": 20,
        "workspace": WS,
        "orch_pane": ORCH_PANE,
        "versions": versions_row(),
    }

    # snapshot focus
    results["pane_current_start"] = cli(["pane", "current", "--current"])
    results["agent_list_start"] = cli(["agent", "list"])

    # --- spawn n=3 immediate after tab create ---
    spawn_rows = []
    kept = []
    for i in range(3):
        name = f"p082-g{i+1}"
        t_create0 = time.perf_counter()
        trec, pane_id, tab_id = tab_create(f"p082-grok-{i+1}")
        create_dt = time.perf_counter() - t_create0
        t_try = time.perf_counter()
        start = start_grok(name, pane_id or "missing")
        start_dt = time.perf_counter() - t_try
        since_create = time.perf_counter() - t_create0
        pi = cli(["pane", "process-info", "--pane", pane_id]) if pane_id else {}
        g, st, ir = agent_status(name) if start["exit"] == 0 else (None, None, None)
        row = {
            "name": name,
            "pane_id": pane_id,
            "tab_id": tab_id,
            "create_dt_s": round(create_dt, 4),
            "start_dt_s": round(start_dt, 4),
            "since_create_s": round(since_create, 4),
            "start_exit": start["exit"],
            "error_code": err_code(start),
            "stdout_head": (start["stdout"] or "")[:1200],
            "stderr_head": (start["stderr"] or "")[:1200],
            "process_info": pi,
            "status_after": st,
            "interactive_ready": ir,
        }
        spawn_rows.append(row)
        if start["exit"] == 0:
            created["agents"].append({"name": name, "pane_id": pane_id, "tab_id": tab_id})
            save_created()
            kept.append({"name": name, "pane_id": pane_id, "tab_id": tab_id, "index": i})
        else:
            # one retry after 250ms if busy
            if err_code(start) == "agent_pane_busy":
                time.sleep(0.25)
                t2 = time.perf_counter()
                start2 = start_grok(name, pane_id or "missing")
                row["retry"] = {
                    "start_dt_s": round(time.perf_counter() - t2, 4),
                    "since_create_s": round(time.perf_counter() - t_create0, 4),
                    "exit": start2["exit"],
                    "error_code": err_code(start2),
                    "stdout_head": (start2["stdout"] or "")[:800],
                    "stderr_head": (start2["stderr"] or "")[:800],
                }
                if start2["exit"] == 0:
                    created["agents"].append({"name": name, "pane_id": pane_id, "tab_id": tab_id})
                    save_created()
                    kept.append({"name": name, "pane_id": pane_id, "tab_id": tab_id, "index": i})
    results["spawn_retry"] = spawn_rows
    dump("spawn-retry.json", spawn_rows)

    # pane split variant
    split_row = {}
    trec, shell_pane, shell_tab = tab_create("p082-split-src")
    split_row["tab_create"] = {"pane": shell_pane, "tab": shell_tab, "exit": trec["exit"], "dt": trec["dt_s"]}
    t_split0 = time.perf_counter()
    split = cli(
        ["pane", "split", shell_pane, "--direction", "right", "--cwd", CWD, "--no-focus"]
    )
    split_js = parse_json(split["stdout"]) or {}
    split_pane = ((split_js.get("result") or {}).get("pane") or {}).get("pane_id")
    if split_pane:
        created["panes"].append(split_pane)
        save_created()
    t_start = time.perf_counter()
    sname = "p082-gsplit"
    sstart = start_grok(sname, split_pane or "missing")
    split_row["split"] = {
        "exit": split["exit"],
        "dt_s": split["dt_s"],
        "split_pane": split_pane,
        "stdout_head": (split["stdout"] or "")[:800],
    }
    split_row["start"] = {
        "name": sname,
        "exit": sstart["exit"],
        "error_code": err_code(sstart),
        "start_dt_s": round(time.perf_counter() - t_start, 4),
        "since_split_s": round(time.perf_counter() - t_split0, 4),
        "stdout_head": (sstart["stdout"] or "")[:800],
        "stderr_head": (sstart["stderr"] or "")[:800],
    }
    if sstart["exit"] == 0:
        created["agents"].append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab})
        save_created()
        kept.append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab, "index": "split"})
    results["spawn_split"] = split_row
    dump("spawn-split.json", split_row)

    # --- turn end: no-focus then focus ---
    turn = {}
    if kept:
        a = kept[0]
        target = a["name"]
        report = str(OUT / "turn-nofocus.md")
        # wait idle first
        wait_until(target, ["idle", "done", "blocked"], 90000)
        prompt = turn_prompt(report, "NOFOCUS")
        t0 = time.perf_counter()
        pr = cli(["agent", "prompt", target, prompt], timeout=30)
        w = wait_until(target, ["working"], 15000)
        turn["nofocus_prompt"] = {
            "exit": pr["exit"],
            "dt_s": pr["dt_s"],
            "error_code": err_code(pr),
            "stdout_head": (pr["stdout"] or "")[:600],
            "wait_working": w,
            "to_working_s": round(time.perf_counter() - t0, 4),
        }
        samples = sample_turn(target, report, duration_s=60, interval=0.5, focus_at_s=None)
        turn["nofocus_samples"] = samples
        turn["nofocus_file"] = os.path.isfile(report)
        turn["nofocus_get_end"], turn["nofocus_status_end"], _ = agent_status(target)
        turn["nofocus_explain_end"] = explain(target)
        turn["nofocus_scroll"] = cli(["pane", "get", a["pane_id"]])
        # alt-screen read after idle
        wait_until(target, ["idle", "done", "blocked"], 30000)
        time.sleep(1.0)
        g2, st2, _ = agent_status(target)
        turn["nofocus_status_before_read"] = st2
        r400 = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=40)
        turn["read_recent_400_idle"] = {
            "exit": r400["exit"],
            "error_code": err_code(r400),
            "dt_s": r400["dt_s"],
            "stdout_len": len(r400["stdout"] or ""),
            "stderr_head": (r400["stderr"] or "")[:800],
            "truncated": None,
            "markers_found": [],
        }
        jsread = parse_json(r400["stdout"])
        text = r400["stdout"] or ""
        if jsread:
            turn["read_recent_400_idle"]["json_keys"] = list(jsread.keys()) if isinstance(jsread, dict) else type(jsread).__name__
            # hunt truncated
            def walk(o, acc):
                if isinstance(o, dict):
                    if "truncated" in o:
                        acc.append(o.get("truncated"))
                    for v in o.values():
                        walk(v, acc)
                    if "text" in o and isinstance(o["text"], str):
                        acc.append(("TEXT", o["text"]))
                elif isinstance(o, list):
                    for v in o:
                        walk(v, acc)
            acc = []
            walk(jsread, acc)
            truncs = [x for x in acc if x is True or x is False]
            texts = [x[1] for x in acc if isinstance(x, tuple)]
            turn["read_recent_400_idle"]["truncated"] = truncs[0] if truncs else None
            if texts:
                text = texts[0]
        found = [m for m in MARKER_LINES if m in text]
        turn["read_recent_400_idle"]["markers_found"] = found
        turn["read_recent_400_idle"]["marker_count"] = len(found)
        turn["read_recent_400_idle"]["text_head"] = text[:1500]
        if os.path.isfile(report):
            body = Path(report).read_text()
            turn["report_marker_count"] = sum(1 for m in MARKER_LINES if m in body)
            turn["report_bytes"] = len(body)

        # working-time read: prompt a longer dummy then read immediately
        wait_until(target, ["idle", "done", "blocked"], 30000)
        busy_prompt = "Count slowly from 1 to 80 in your reply, one number per line, then stop. Do not write files. Do not use tools."
        prb = cli(["agent", "prompt", target, busy_prompt], timeout=20)
        wait_until(target, ["working"], 15000)
        rbusy = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=20)
        turn["read_while_working"] = {
            "prompt_exit": prb["exit"],
            "read_exit": rbusy["exit"],
            "error_code": err_code(rbusy),
            "stderr_head": (rbusy["stderr"] or "")[:800],
            "stdout_head": (rbusy["stdout"] or "")[:400],
        }
        wait_until(target, ["idle", "done", "blocked"], 90000)

    if len(kept) > 1:
        b = kept[1]
        target = b["name"]
        report = str(OUT / "turn-focus.md")
        wait_until(target, ["idle", "done", "blocked"], 90000)
        prompt = turn_prompt(report, "FOCUS")
        t0 = time.perf_counter()
        pr = cli(["agent", "prompt", target, prompt], timeout=30)
        w = wait_until(target, ["working"], 15000)
        turn["focus_prompt"] = {
            "exit": pr["exit"],
            "dt_s": pr["dt_s"],
            "error_code": err_code(pr),
            "wait_working": w,
            "to_working_s": round(time.perf_counter() - t0, 4),
        }
        samples = sample_turn(
            target, report, duration_s=60, interval=0.5, focus_at_s=8.0, focus_tab=b["tab_id"]
        )
        turn["focus_samples"] = samples
        turn["focus_file"] = os.path.isfile(report)
        _, turn["focus_status_end"], _ = agent_status(target)
        turn["focus_explain_end"] = explain(target)
        wait_until(target, ["idle", "done", "blocked"], 60000)
        r400 = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=40)
        text = r400["stdout"] or ""
        jsread = parse_json(r400["stdout"])
        if jsread:
            def walk_text(o, acc):
                if isinstance(o, dict):
                    if "text" in o and isinstance(o["text"], str):
                        acc.append(o["text"])
                    if "truncated" in o:
                        acc.append(("trunc", o["truncated"]))
                    for v in o.values():
                        walk_text(v, acc)
                elif isinstance(o, list):
                    for v in o:
                        walk_text(v, acc)
            acc = []
            walk_text(jsread, acc)
            texts = [x for x in acc if isinstance(x, str)]
            truncs = [x[1] for x in acc if isinstance(x, tuple)]
            if texts:
                text = texts[0]
            turn["focus_read_truncated"] = truncs[0] if truncs else None
        turn["focus_read_marker_count"] = sum(1 for m in MARKER_LINES if m in text)
        turn["focus_read_exit"] = r400["exit"]
        turn["focus_read_error"] = err_code(r400)

    results["turn"] = turn
    dump("turn-end.json", turn)

    # --- delivery n=3 + 500-char ---
    delivery = []
    dest = kept[2] if len(kept) > 2 else (kept[0] if kept else None)
    if dest:
        wait_until(dest["name"], ["idle", "done", "blocked"], 90000)
        for n in range(3):
            t1 = time.perf_counter()
            p = cli(
                [
                    "agent",
                    "prompt",
                    dest["name"],
                    f"Reply with only the token PONG082_{n+1} and stop. Do not use tools.",
                ],
                timeout=20,
            )
            w = wait_until(dest["name"], ["working"], 15000)
            g, st, _ = agent_status(dest["name"])
            delivery.append(
                {
                    "n": n + 1,
                    "prompt_exit": p["exit"],
                    "prompt_dt": p["dt_s"],
                    "prompt_error": err_code(p),
                    "prompt_status_in_result": None,
                    "wait_working_exit": w["exit"],
                    "wait_working_dt": w["dt_s"],
                    "wait_error": err_code(w),
                    "get_status": st,
                    "since_prompt_s": round(time.perf_counter() - t1, 4),
                    "prompt_stdout_head": (p["stdout"] or "")[:500],
                }
            )
            pjs = parse_json(p["stdout"]) or {}
            try:
                delivery[-1]["prompt_status_in_result"] = ((pjs.get("result") or {}).get("agent") or {}).get(
                    "agent_status"
                )
            except Exception:
                pass
            wait_until(dest["name"], ["idle", "done", "blocked"], 60000)
        # 500-char prompt
        payload = ("ALPHA082-" + ("xyz123" * 80))[:500]
        assert len(payload) == 500
        wait_until(dest["name"], ["idle", "done", "blocked"], 60000)
        t1 = time.perf_counter()
        longp = (
            "Repeat back the first 20 and last 20 characters of the following payload, "
            "then stop. Payload follows on the next line.\n" + payload
        )
        p = cli(["agent", "prompt", dest["name"], longp], timeout=30)
        w = wait_until(dest["name"], ["working"], 15000)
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
        wait_until(dest["name"], ["idle", "done", "blocked"], 90000)
        r = cli(["agent", "read", dest["name"], "--source", "recent", "--lines", "80"])
        results["prompt_500"]["read_head"] = (r["stdout"] or "")[:1500]
        results["prompt_500"]["head_in_read"] = payload[:20] in (r["stdout"] or "")
        results["prompt_500"]["tail_in_read"] = payload[-20:] in (r["stdout"] or "")
    results["delivery_n3"] = delivery
    dump("delivery.json", {"delivery": delivery, "prompt_500": results.get("prompt_500")})

    # --- agent wait on pane we then close ---
    close_wait = {}
    if kept:
        victim = kept[-1]
        # start wait in a thread
        wait_rec = {}

        def _wait():
            wait_rec["rec"] = cli(
                [
                    "agent",
                    "wait",
                    victim["name"],
                    "--until",
                    "working",
                    "--timeout",
                    "20000",
                ],
                timeout=25,
            )
            wait_rec["ended"] = time.time()

        th = threading.Thread(target=_wait, daemon=True)
        t_wait0 = time.time()
        th.start()
        time.sleep(0.4)
        t_close0 = time.time()
        close_rec = close_tab(victim["tab_id"])
        th.join(timeout=22)
        close_wait = {
            "victim": victim,
            "close": close_rec,
            "close_dt_s": round(time.time() - t_close0, 4),
            "wait": wait_rec.get("rec"),
            "wait_error": err_code(wait_rec.get("rec") or {}),
            "wait_elapsed_s": round((wait_rec.get("ended") or time.time()) - t_wait0, 4),
        }
        # remove from kept/created tabs so cleanup doesn't double-close
        created["tabs"] = [t for t in created["tabs"] if t != victim["tab_id"]]
        kept[:] = [k for k in kept if k["name"] != victim["name"]]
        save_created()
    results["wait_on_close"] = close_wait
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
        created["agents"].append({"name": cname, "pane_id": cpane, "tab_id": ctab})
        save_created()
        wait_until(cname, ["idle", "done", "blocked"], 60000)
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
        _, st, _ = agent_status(cname)
        blocked["status_after_wait"] = st
        blocked["explain_blocked"] = explain(cname)
        blocked["read_blocked"] = cli(["agent", "read", cname, "--source", "recent", "--lines", "80"])
        # prompt while blocked
        pr2 = cli(["agent", "prompt", cname, "this should be rejected with agent_blocked"], timeout=15)
        blocked["prompt_while_blocked"] = {
            "exit": pr2["exit"],
            "dt_s": pr2["dt_s"],
            "error_code": err_code(pr2),
            "stdout_head": (pr2["stdout"] or "")[:800],
            "stderr_head": (pr2["stderr"] or "")[:800],
        }
        # deny via send-keys esc
        sk = cli(["agent", "send-keys", cname, "esc"])
        blocked["send_esc"] = {"exit": sk["exit"], "dt_s": sk["dt_s"], "stdout_head": (sk["stdout"] or "")[:400]}
        widle = wait_until(cname, ["idle", "done"], 30000)
        blocked["wait_idle_after_deny"] = {
            "exit": widle["exit"],
            "dt_s": widle["dt_s"],
            "error_code": err_code(widle),
        }
        _, st2, _ = agent_status(cname)
        blocked["status_after_deny"] = st2
        # if still blocked, try n / down+enter? last resort second esc
        if st2 == "blocked":
            sk2 = cli(["agent", "send-keys", cname, "esc"])
            blocked["send_esc_2"] = {"exit": sk2["exit"]}
            wait_until(cname, ["idle", "done", "blocked"], 15000)
            _, st2, _ = agent_status(cname)
            blocked["status_after_deny2"] = st2
    results["agent_blocked"] = blocked
    dump("agent-blocked.json", blocked)

    # --- events extra: wait current-state match on a live probe pane ---
    if kept:
        tgt_pane = kept[0]["pane_id"]
        results["events_wait_current"] = sock_call(
            "events.wait",
            {
                "timeout_ms": 500,
                "match_event": {
                    "event": "pane_agent_status_changed",
                    "pane_id": tgt_pane,
                    "agent_status": "idle",
                },
            },
            timeout=3,
        )

    dump("live-results.json", {k: v for k, v in results.items() if k not in ("agent_list_start",)})
    dump("created-final.json", created)
    print("LIVE_PROBE_DONE")
    print(
        json.dumps(
            {
                "created": created,
                "spawned": len(spawn_rows),
                "kept": [k["name"] for k in kept],
                "blocked_status": blocked.get("status_after_wait"),
                "wait_on_close": close_wait.get("wait_error"),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
