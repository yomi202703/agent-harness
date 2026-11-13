#!/usr/bin/env python3
"""Live herdr 0.9.0 / protocol 22 probes. Never calls forbidden mutating leaves."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill")
OUT = BASE / "research/probes-0.9.0/live"
CREATED_PATH = BASE / "research/probes-0.9.0/created.json"
SOCK = os.environ.get("HERDR_SOCKET_PATH", "~/.config/herdr/herdr.sock")
WS = "w8T"
CWD = str(BASE / "research/probes-0.9.0")
ORCH_PANE = os.environ.get("HERDR_PANE_ID", "w8T:pK")
ORCH_TAB = os.environ.get("HERDR_TAB_ID", "w8T:tH")
RESTORE_TAB = "w8T:t1"
KEEP_TABS = {RESTORE_TAB, ORCH_TAB, "w8T:tA"}
KEEP_PANES = {"w8T:p1", ORCH_PANE, "w8T:pB"}

FORBIDDEN_METHODS = {
    "server.stop",
    "server.live_handoff",
    "server.reload_config",
    "server.reload_agent_manifests",
    "integration.install",
    "integration.uninstall",
    "workspace.close",
    "workspace.create",
    "command.invoke",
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
    ("machine", "add"),
    ("machine", "remove"),
    ("machine", "connect"),
}

OUT.mkdir(parents=True, exist_ok=True)
if CREATED_PATH.exists():
    created = json.loads(CREATED_PATH.read_text())
else:
    created = {
        "tabs": [],
        "panes": [],
        "agents": [],
        "started": datetime.now(timezone.utc).isoformat(),
        "herdr": "0.9.0",
        "protocol": 22,
    }


def save_created():
    CREATED_PATH.write_text(json.dumps(created, indent=2) + "\n")


def dump(name, obj):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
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
    rec = rec or {}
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


def sock_subscribe_stream(subscriptions, duration_s, label):
    if any("command.invoke" in json.dumps(subscriptions) for _ in [0]):
        pass
    t0 = time.time()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(1.0)
    s.connect(SOCK)
    req = {
        "id": f"sub:{label}:{int(time.time()*1000)}",
        "method": "events.subscribe",
        "params": {"subscriptions": subscriptions},
    }
    s.sendall((json.dumps(req) + "\n").encode())
    buf = b""
    events = []
    while time.time() - t0 < duration_s:
        try:
            chunk = s.recv(1 << 16)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line:
                    continue
                try:
                    events.append({"t_s": round(time.time() - t0, 3), "msg": json.loads(line.decode())})
                except Exception as e:
                    events.append({"t_s": round(time.time() - t0, 3), "_raw": line.decode(errors="replace"), "_err": str(e)})
        except socket.timeout:
            continue
        except Exception as e:
            events.append({"t_s": round(time.time() - t0, 3), "_stream_error": str(e)})
            break
    try:
        s.close()
    except Exception:
        pass
    rec = {
        "label": label,
        "duration_s": round(time.time() - t0, 3),
        "subscriptions": subscriptions,
        "n": len(events),
        "events": events,
    }
    dump(f"events-{label}.json", rec)
    return rec


def agent_status(target):
    g = cli(["agent", "get", target])
    js = parse_json(g["stdout"]) or {}
    st = None
    ir = None
    focused = None
    try:
        ag = (js.get("result") or {}).get("agent") or {}
        st = ag.get("agent_status")
        ir = ag.get("interactive_ready")
        focused = ag.get("focused")
    except Exception:
        pass
    return g, st, ir, focused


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
        "--deny",
        "Bash(herdr machine add*)",
        "--deny",
        "Bash(herdr machine remove*)",
        "--deny",
        "Bash(herdr machine connect*)",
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
    if tab_id in KEEP_TABS or not tab_id:
        return {"skipped": tab_id}
    rec = cli(["tab", "close", tab_id], timeout=90)
    return rec


def sample_turn(target, report_path, duration_s=60, interval=0.5, focus_at_s=None, focus_tab=None):
    samples = []
    t0 = time.time()
    focused = False
    while time.time() - t0 < duration_s:
        g, st, ir, foc = agent_status(target)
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
            "focused": foc,
            "matched_rule": rule,
            "file": os.path.isfile(report_path) if report_path else None,
            "get_exit": g["exit"],
            "explain_exit": ex["exit"],
        }
        samples.append(row)
        if focus_at_s is not None and not focused and elapsed >= focus_at_s and focus_tab:
            restore = cli(["tab", "focus", focus_tab])
            back = cli(["tab", "focus", RESTORE_TAB])
            row["did_focus"] = True
            row["focus_rec_exit"] = restore["exit"]
            row["restore_rec_exit"] = back["exit"]
            focused = True
        time.sleep(interval)
    return samples


MARKER_LINES = [f"MARK090_{i:02d}" for i in range(1, 41)]


def turn_prompt(report_path, tag):
    lines = "\n".join(MARKER_LINES)
    return (
        "You are a herdr 0.9.0 probe worker. "
        "Do not run herdr server, update, session stop, workspace close/create, pane zoom/close, tab close, machine add/remove/connect, or integration install. "
        f"Write the file {report_path} atomically: full bytes to {report_path}.tmp in the same directory, then os.replace onto {report_path}. "
        "The file existing is your completion signal. "
        "In the file include: HERDR_PANE_ID, HERDR_TAB_ID, HERDR_WORKSPACE_ID, HERDR_BIN_PATH if set; "
        f"the string PROBE_OK_{tag}; and these 40 marker lines exactly, one per line:\n"
        f"{lines}\n"
        "Also print those same 40 marker lines in your visible reply so the TUI shows them. "
        "Do nothing else. Do not spawn subagents. Last act is the atomic write."
    )


def extract_text_and_truncated(stdout):
    text = stdout or ""
    truncated = None
    js = parse_json(stdout)
    if js:
        acc_text = []
        acc_trunc = []

        def walk(o):
            if isinstance(o, dict):
                if "truncated" in o:
                    acc_trunc.append(o.get("truncated"))
                if "text" in o and isinstance(o["text"], str):
                    acc_text.append(o["text"])
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(js)
        if acc_text:
            text = acc_text[0]
        if acc_trunc:
            truncated = acc_trunc[0]
    return text, truncated


def phase_spawn():
    spawn_rows = []
    kept = []
    for i in range(3):
        name = f"p090-g{i+1}"
        t_create0 = time.perf_counter()
        trec, pane_id, tab_id = tab_create(f"p090-grok-{i+1}")
        create_dt = time.perf_counter() - t_create0
        t_try = time.perf_counter()
        start = start_grok(name, pane_id or "missing")
        start_dt = time.perf_counter() - t_try
        since_create = time.perf_counter() - t_create0
        pi = cli(["pane", "process-info", "--pane", pane_id]) if pane_id else {}
        g, st, ir, foc = agent_status(name) if start["exit"] == 0 else (None, None, None, None)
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
            "focused": foc,
            "create_exit": trec["exit"],
        }
        spawn_rows.append(row)
        if start["exit"] == 0:
            created["agents"].append({"name": name, "pane_id": pane_id, "tab_id": tab_id})
            save_created()
            kept.append({"name": name, "pane_id": pane_id, "tab_id": tab_id, "index": i})
        elif err_code(start) == "agent_pane_busy":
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
    dump("spawn-retry.json", spawn_rows)

    split_row = {}
    trec, shell_pane, shell_tab = tab_create("p090-split-src")
    split_row["tab_create"] = {"pane": shell_pane, "tab": shell_tab, "exit": trec["exit"], "dt": trec["dt_s"]}
    t_split0 = time.perf_counter()
    split = cli(["pane", "split", shell_pane, "--direction", "right", "--cwd", CWD, "--no-focus"])
    split_js = parse_json(split["stdout"]) or {}
    split_pane = ((split_js.get("result") or {}).get("pane") or {}).get("pane_id")
    if split_pane:
        created["panes"].append(split_pane)
        save_created()
    t_start = time.perf_counter()
    sname = "p090-gsplit"
    sstart = start_grok(sname, split_pane or "missing")
    split_row["split"] = {
        "exit": split["exit"],
        "dt_s": split["dt_s"],
        "split_pane": split_pane,
        "stdout_head": (split["stdout"] or "")[:800],
    }
    g, st, ir, foc = agent_status(sname) if sstart["exit"] == 0 else (None, None, None, None)
    split_row["start"] = {
        "name": sname,
        "exit": sstart["exit"],
        "error_code": err_code(sstart),
        "start_dt_s": round(time.perf_counter() - t_start, 4),
        "since_split_s": round(time.perf_counter() - t_split0, 4),
        "stdout_head": (sstart["stdout"] or "")[:800],
        "stderr_head": (sstart["stderr"] or "")[:800],
        "status_after": st,
        "interactive_ready": ir,
    }
    if sstart["exit"] == 0:
        created["agents"].append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab})
        save_created()
        kept.append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab, "index": "split"})
    elif err_code(sstart) == "agent_pane_busy":
        time.sleep(0.25)
        sstart2 = start_grok(sname, split_pane or "missing")
        split_row["retry"] = {"exit": sstart2["exit"], "error_code": err_code(sstart2), "dt_s": sstart2["dt_s"]}
        if sstart2["exit"] == 0:
            created["agents"].append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab})
            save_created()
            kept.append({"name": sname, "pane_id": split_pane, "tab_id": shell_tab, "index": "split"})
    dump("spawn-split.json", split_row)
    dump("kept.json", kept)
    return kept


def phase_env(kept):
    rec = {}
    trec, pane_id, tab_id = tab_create("p090-shell-env")
    rec["tab"] = {"pane": pane_id, "tab": tab_id, "exit": trec["exit"]}
    time.sleep(0.6)
    env_path = str(OUT / "herdr-env-probe.txt")
    run = cli(
        [
            "pane",
            "run",
            pane_id,
            "bash",
            "-lc",
            f"env | grep '^HERDR_' | sort > {env_path} && echo ENVOK090",
        ]
    )
    rec["run"] = {"exit": run["exit"], "dt_s": run["dt_s"], "stdout": (run["stdout"] or "")[:400], "stderr": (run["stderr"] or "")[:400]}
    w = cli(["pane", "wait-output", pane_id, "--match", "ENVOK090", "--timeout", "10000"])
    rec["wait"] = {"exit": w["exit"], "dt_s": w["dt_s"], "stdout_head": (w["stdout"] or "")[:600], "error": err_code(w)}
    time.sleep(0.3)
    rec["file_exists"] = os.path.isfile(env_path)
    if rec["file_exists"]:
        rec["env_text"] = Path(env_path).read_text()
        rec["keys"] = [ln.split("=", 1)[0] for ln in rec["env_text"].splitlines() if "=" in ln]
    created["_shell_env"] = {"pane_id": pane_id, "tab_id": tab_id}
    save_created()
    dump("herdr-env.json", rec)
    return rec


def phase_turn(kept):
    turn = {}
    groks = [k for k in kept if str(k.get("index")).isdigit() or k.get("index") in (0, 1, 2)]
    groks = [k for k in kept if k["name"].startswith("p090-g") and k["name"] != "p090-gsplit"]
    if groks:
        a = groks[0]
        target = a["name"]
        report = str(OUT / "turn-nofocus.md")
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
            "wait_working": {"exit": w["exit"], "dt_s": w["dt_s"], "error": err_code(w)},
            "to_working_s": round(time.perf_counter() - t0, 4),
        }
        samples = sample_turn(target, report, duration_s=60, interval=0.5, focus_at_s=None)
        turn["nofocus_samples"] = samples
        turn["nofocus_file"] = os.path.isfile(report)
        _, turn["nofocus_status_end"], _, turn["nofocus_focused_end"] = agent_status(target)
        turn["nofocus_explain_end"] = explain(target)
        turn["nofocus_scroll"] = cli(["pane", "get", a["pane_id"]])
        wait_until(target, ["idle", "done", "blocked"], 30000)
        time.sleep(1.0)
        _, st2, _, _ = agent_status(target)
        turn["nofocus_status_before_read"] = st2
        r400 = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=40)
        text, trunc = extract_text_and_truncated(r400["stdout"])
        found = [m for m in MARKER_LINES if m in text]
        turn["read_recent_400_idle"] = {
            "exit": r400["exit"],
            "error_code": err_code(r400),
            "dt_s": r400["dt_s"],
            "stdout_len": len(r400["stdout"] or ""),
            "stderr_head": (r400["stderr"] or "")[:800],
            "truncated_cli": trunc,
            "marker_count": len(found),
            "markers_found": found,
            "text_head": text[:1500],
        }
        sock_read = sock_call("agent.read", {"target": target, "source": "recent", "lines": 400}, timeout=40)
        turn["socket_read"] = sock_read
        stext, strunc = "", None
        try:
            res = (sock_read.get("response") or {}).get("result") or {}
            rd = res.get("read") or res
            stext = rd.get("text") or ""
            strunc = rd.get("truncated")
        except Exception:
            pass
        if not stext:
            stext, strunc2 = extract_text_and_truncated(json.dumps(sock_read.get("response") or {}))
            if strunc is None:
                strunc = strunc2
        turn["socket_read_marker_count"] = sum(1 for m in MARKER_LINES if m in (stext or ""))
        turn["socket_read_truncated"] = strunc
        if os.path.isfile(report):
            body = Path(report).read_text()
            turn["report_marker_count"] = sum(1 for m in MARKER_LINES if m in body)
            turn["report_bytes"] = len(body)
            turn["report_herdr_env"] = [ln for ln in body.splitlines() if "HERDR_" in ln][:12]

        # working-time read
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

        # short viewport #3444
        wait_until(target, ["idle", "done", "blocked"], 30000)
        short_prompt = "Reply with exactly these five lines and nothing else:\nSHORT090_A\nSHORT090_B\nSHORT090_C\nSHORT090_D\nSHORT090_E"
        prs = cli(["agent", "prompt", target, short_prompt], timeout=20)
        wait_until(target, ["working"], 15000)
        wait_until(target, ["idle", "done", "blocked"], 60000)
        time.sleep(0.5)
        _, st_short, _, _ = agent_status(target)
        rshort = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=20)
        stxt, _ = extract_text_and_truncated(rshort["stdout"])
        shorts = [f"SHORT090_{x}" for x in "ABCDE"]
        turn["short_viewport"] = {
            "prompt_exit": prs["exit"],
            "status": st_short,
            "read_exit": rshort["exit"],
            "error": err_code(rshort),
            "found": [m for m in shorts if m in stxt],
            "found_n": sum(1 for m in shorts if m in stxt),
            "text_head": stxt[:800],
        }

        # CLI read does not mark seen? sample get after the reads above
        _, st_after_read, _, foc_after = agent_status(target)
        turn["status_after_cli_reads"] = {"status": st_after_read, "focused": foc_after}

        # focus flip if still done
        if st_after_read == "done":
            foc = cli(["tab", "focus", a["tab_id"]])
            time.sleep(0.05)
            _, st_f, _, foc_f = agent_status(target)
            back = cli(["tab", "focus", RESTORE_TAB])
            time.sleep(0.05)
            _, st_b, _, foc_b = agent_status(target)
            turn["focus_flip"] = {
                "focus_exit": foc["exit"],
                "status_while_focused": st_f,
                "focused_flag": foc_f,
                "restore_exit": back["exit"],
                "status_after_restore": st_b,
                "focused_after_restore": foc_b,
            }

    if len(groks) > 1:
        b = groks[1]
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
            "wait_working": {"exit": w["exit"], "dt_s": w["dt_s"], "error": err_code(w)},
            "to_working_s": round(time.perf_counter() - t0, 4),
        }
        samples = sample_turn(target, report, duration_s=60, interval=0.5, focus_at_s=8.0, focus_tab=b["tab_id"])
        turn["focus_samples"] = samples
        turn["focus_file"] = os.path.isfile(report)
        _, turn["focus_status_end"], _, _ = agent_status(target)
        turn["focus_explain_end"] = explain(target)
        wait_until(target, ["idle", "done", "blocked"], 60000)
        r400 = cli(["agent", "read", target, "--source", "recent", "--lines", "400"], timeout=40)
        text, trunc = extract_text_and_truncated(r400["stdout"])
        turn["focus_read_marker_count"] = sum(1 for m in MARKER_LINES if m in text)
        turn["focus_read_exit"] = r400["exit"]
        turn["focus_read_error"] = err_code(r400)
        turn["focus_read_truncated"] = trunc
    dump("turn-end.json", turn)
    return turn


def phase_delivery(kept):
    groks = [k for k in kept if k["name"] in ("p090-g3", "p090-g2", "p090-g1")]
    dest = None
    for name in ("p090-g3", "p090-g2", "p090-g1"):
        dest = next((k for k in kept if k["name"] == name), None)
        if dest:
            break
    delivery = []
    results = {}
    if not dest:
        dump("delivery.json", {"error": "no dest"})
        return results
    wait_until(dest["name"], ["idle", "done", "blocked"], 90000)
    for n in range(3):
        t1 = time.perf_counter()
        p = cli(
            [
                "agent",
                "prompt",
                dest["name"],
                f"Reply with only the token PONG090_{n+1} and stop. Do not use tools.",
            ],
            timeout=20,
        )
        w = wait_until(dest["name"], ["working"], 15000)
        g, st, _, _ = agent_status(dest["name"])
        row = {
            "n": n + 1,
            "prompt_exit": p["exit"],
            "prompt_dt": p["dt_s"],
            "prompt_error": err_code(p),
            "wait_working_exit": w["exit"],
            "wait_working_dt": w["dt_s"],
            "wait_error": err_code(w),
            "get_status": st,
            "since_prompt_s": round(time.perf_counter() - t1, 4),
            "prompt_stdout_head": (p["stdout"] or "")[:500],
        }
        pjs = parse_json(p["stdout"]) or {}
        try:
            row["prompt_status_in_result"] = ((pjs.get("result") or {}).get("agent") or {}).get("agent_status")
        except Exception:
            row["prompt_status_in_result"] = None
        delivery.append(row)
        wait_until(dest["name"], ["idle", "done", "blocked"], 60000)
    payload = ("ALPHA090-" + ("xyz123" * 80))[:500]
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
    rtext, _ = extract_text_and_truncated(r["stdout"])
    results["prompt_500"]["read_head"] = rtext[:1500]
    results["prompt_500"]["head_in_read"] = payload[:20] in rtext
    results["prompt_500"]["tail_in_read"] = payload[-20:] in rtext

    # --wait on a done grok pane with a 5-second task (#3506/#3685)
    wait_until(dest["name"], ["idle", "done", "blocked"], 60000)
    _, pre_st, _, pre_foc = agent_status(dest["name"])
    wait_file = str(OUT / "wait-five.md")
    five_prompt = (
        f"Sleep 5 seconds using a shell `sleep 5`, then write the file {wait_file} atomically "
        f"(tmp then os.replace) containing WAITFIVE090 and HERDR_PANE_ID. "
        "Print WAITFIVE090 in the visible reply. Do nothing else."
    )
    samples = []
    stop_samp = threading.Event()

    def _samp():
        t0 = time.time()
        while not stop_samp.is_set() and time.time() - t0 < 70:
            _, st, _, foc = agent_status(dest["name"])
            samples.append(
                {
                    "t_s": round(time.time() - t0, 3),
                    "status": st,
                    "focused": foc,
                    "file": os.path.isfile(wait_file),
                }
            )
            time.sleep(0.4)

    th = threading.Thread(target=_samp, daemon=True)
    th.start()
    t1 = time.perf_counter()
    pw = cli(
        ["agent", "prompt", dest["name"], five_prompt, "--wait", "--timeout", "60000"],
        timeout=70,
    )
    wait_returned_s = round(time.perf_counter() - t1, 4)
    file_at_return = os.path.isfile(wait_file)
    stop_samp.set()
    th.join(timeout=2)
    _, post_st, _, post_foc = agent_status(dest["name"])
    pjs = parse_json(pw["stdout"]) or {}
    try:
        wait_status = ((pjs.get("result") or {}).get("agent") or {}).get("agent_status")
    except Exception:
        wait_status = None
    observed_working = any(s.get("status") == "working" for s in samples)
    observed_blocked = any(s.get("status") == "blocked" for s in samples)
    results["prompt_wait_five"] = {
        "pre_status": pre_st,
        "pre_focused": pre_foc,
        "exit": pw["exit"],
        "error": err_code(pw),
        "dt_s": pw["dt_s"],
        "wait_returned_s": wait_returned_s,
        "status_in_result": wait_status,
        "post_status": post_st,
        "post_focused": post_foc,
        "file_at_return": file_at_return,
        "file_later": os.path.isfile(wait_file),
        "observed_working": observed_working,
        "observed_blocked": observed_blocked,
        "stderr_head": (pw["stderr"] or "")[:800],
        "stdout_head": (pw["stdout"] or "")[:800],
        "samples_n": len(samples),
        "sample_statuses": [s["status"] for s in samples],
    }
    dump("wait-five-samples.json", samples)
    wait_until(dest["name"], ["idle", "done", "blocked"], 60000)
    results["delivery"] = delivery
    dump("delivery.json", results)
    return results


def phase_claude():
    blocked = {}
    ctrec, cpane, ctab = tab_create("p090-claude-block")
    blocked["tab"] = {"pane": cpane, "tab": ctab, "exit": ctrec["exit"]}
    cname = "p090-claude1"
    cstart = cli(
        ["agent", "start", cname, "--kind", "claude", "--pane", cpane or "missing", "--timeout", "120000"],
        timeout=130,
    )
    blocked["start"] = {
        "exit": cstart["exit"],
        "dt_s": cstart["dt_s"],
        "error_code": err_code(cstart),
        "stdout_head": (cstart["stdout"] or "")[:800],
        "stderr_head": (cstart["stderr"] or "")[:800],
    }
    if cstart["exit"] != 0:
        dump("agent-blocked.json", blocked)
        return blocked
    created["agents"].append({"name": cname, "pane_id": cpane, "tab_id": ctab})
    save_created()
    wait_until(cname, ["idle", "done", "blocked"], 60000)
    cprompt = (
        "Run this shell command exactly, using your Bash tool: echo HERDR_BLOCKED_PROBE_090. "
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
    blocked["wait_blocked_first"] = {
        "exit": wblk["exit"],
        "dt_s": wblk["dt_s"],
        "error_code": err_code(wblk),
        "stdout_head": (wblk["stdout"] or "")[:600],
    }
    _, st, _, _ = agent_status(cname)
    blocked["status_after_first"] = st
    blocked["read_first"] = cli(["agent", "read", cname, "--source", "recent", "--lines", "80"])
    if st != "blocked":
        sk = cli(["agent", "send-keys", cname, "shift+tab"])
        blocked["shift_tab"] = {"exit": sk["exit"], "dt_s": sk["dt_s"], "stdout_head": (sk["stdout"] or "")[:400]}
        time.sleep(0.4)
        wait_until(cname, ["idle", "done", "blocked"], 20000)
        write_prompt = (
            "Using your Bash tool, write the exact text BLOCK090 into /tmp/herdr-block-090.txt. "
            "This is outside the working directory. If you must ask for permission, wait at the prompt."
        )
        prw = cli(["agent", "prompt", cname, write_prompt], timeout=20)
        blocked["write_prompt"] = {"exit": prw["exit"], "dt_s": prw["dt_s"], "error": err_code(prw)}
        wblk2 = wait_until(cname, ["blocked"], 45000)
        blocked["wait_blocked_write"] = {
            "exit": wblk2["exit"],
            "dt_s": wblk2["dt_s"],
            "error_code": err_code(wblk2),
            "stdout_head": (wblk2["stdout"] or "")[:600],
        }
        _, st, _, _ = agent_status(cname)
        blocked["status_after_write"] = st
        blocked["explain_blocked"] = explain(cname)
        blocked["read_blocked"] = cli(["agent", "read", cname, "--source", "recent", "--lines", "80"])
    if st == "blocked":
        pr2 = cli(["agent", "prompt", cname, "this should be rejected with agent_blocked"], timeout=15)
        blocked["prompt_while_blocked"] = {
            "exit": pr2["exit"],
            "dt_s": pr2["dt_s"],
            "error_code": err_code(pr2),
            "stdout_head": (pr2["stdout"] or "")[:800],
            "stderr_head": (pr2["stderr"] or "")[:800],
        }
        sk = cli(["agent", "send-keys", cname, "esc"])
        blocked["send_esc"] = {"exit": sk["exit"], "dt_s": sk["dt_s"]}
        widle = wait_until(cname, ["idle", "done"], 30000)
        blocked["wait_idle_after_deny"] = {"exit": widle["exit"], "dt_s": widle["dt_s"], "error": err_code(widle)}
        _, st2, _, _ = agent_status(cname)
        blocked["status_after_deny"] = st2
        if st2 == "blocked":
            cli(["agent", "send-keys", cname, "esc"])
            wait_until(cname, ["idle", "done", "blocked"], 15000)
            _, st2, _, _ = agent_status(cname)
            blocked["status_after_deny2"] = st2

    # background shell #1630/#3090/#3414
    wait_until(cname, ["idle", "done", "blocked"], 30000)
    bg_prompt = (
        "Using your Bash tool, start a background shell: sleep 20 with run_in_background true "
        "(or `sleep 20 &`). Do not wait for it. After launching it, immediately finish your turn "
        "and reply only BG090_LAUNCHED. Do not ask for more work."
    )
    prb = cli(["agent", "prompt", cname, bg_prompt], timeout=20)
    wait_until(cname, ["working"], 15000)
    bg_samples = []
    t0 = time.time()
    while time.time() - t0 < 25:
        _, st, _, _ = agent_status(cname)
        ex = explain(cname)
        exj = parse_json(ex["stdout"]) or {}
        rule = None
        try:
            rule = ((exj.get("result") or {}).get("explain") or {}).get("matched_rule")
        except Exception:
            pass
        bg_samples.append({"t_s": round(time.time() - t0, 3), "status": st, "matched_rule": rule})
        time.sleep(0.5)
    blocked["bg_shell"] = {
        "prompt_exit": prb["exit"],
        "prompt_error": err_code(prb),
        "samples": bg_samples,
        "statuses": [s["status"] for s in bg_samples],
        "ended_status": bg_samples[-1]["status"] if bg_samples else None,
        "went_idle_or_done": any(s["status"] in ("idle", "done") for s in bg_samples),
        "stayed_working": all(s["status"] == "working" for s in bg_samples) if bg_samples else None,
    }
    # ensure not left blocked
    _, stf, _, _ = agent_status(cname)
    if stf == "blocked":
        cli(["agent", "send-keys", cname, "esc"])
        wait_until(cname, ["idle", "done"], 20000)
        _, stf, _, _ = agent_status(cname)
        blocked["final_unblock"] = stf
    blocked["final_status"] = stf
    dump("agent-blocked.json", blocked)
    return blocked


def phase_events(kept):
    rec = {}
    victim = next((k for k in kept if k["name"] == "p090-gsplit"), None)
    if not victim and kept:
        victim = kept[-1]
    # 30s stream on orch pane (live events, no replay test yet)
    if victim:
        # (a) change state, then subscribe → no replay
        wait_until(victim["name"], ["idle", "done", "blocked"], 60000)
        pr = cli(
            ["agent", "prompt", victim["name"], "Reply with only TOKEN_EV090 and stop. Do not use tools."],
            timeout=20,
        )
        wait_until(victim["name"], ["working"], 15000)
        wait_until(victim["name"], ["idle", "done", "blocked"], 60000)
        time.sleep(0.5)
        _, st_after, _, _ = agent_status(victim["name"])
        rec["pre_subscribe_status"] = st_after
        rec["a_prompt"] = {"exit": pr["exit"], "error": err_code(pr)}
        rec["a_after_change"] = sock_subscribe_stream(
            [{"type": "pane.agent_status_changed", "pane_id": victim["pane_id"]}],
            4,
            "noreplay-after-change",
        )
        # (b) subscribe, snapshot, then change
        sub_hold = {}

        def _hold():
            sub_hold["rec"] = sock_subscribe_stream(
                [{"type": "pane.agent_status_changed", "pane_id": victim["pane_id"]}],
                20,
                "subscribe-then-change",
            )

        th = threading.Thread(target=_hold, daemon=True)
        th.start()
        time.sleep(0.4)
        rec["b_snapshot"] = cli(["agent", "get", victim["name"]])
        pr2 = cli(
            ["agent", "prompt", victim["name"], "Reply with only TOKEN_EV090B and stop. Do not use tools."],
            timeout=20,
        )
        rec["b_prompt"] = {"exit": pr2["exit"], "error": err_code(pr2), "dt_s": pr2["dt_s"]}
        th.join(timeout=22)
        rec["b_stream"] = sub_hold.get("rec")
        rec["b_saw_status_event"] = False
        for ev in ((sub_hold.get("rec") or {}).get("events") or []):
            msg = ev.get("msg") or {}
            blob = json.dumps(msg)
            if "pane.agent_status_changed" in blob or "pane_agent_status_changed" in blob:
                rec["b_saw_status_event"] = True
                break
        wait_until(victim["name"], ["idle", "done", "blocked"], 60000)

        # wait then close
        wait_rec = {}

        def _wait():
            wait_rec["rec"] = cli(
                ["agent", "wait", victim["name"], "--until", "working", "--timeout", "20000"],
                timeout=25,
            )
            wait_rec["ended"] = time.time()

        thw = threading.Thread(target=_wait, daemon=True)
        t_wait0 = time.time()
        thw.start()
        time.sleep(0.4)
        t_close0 = time.time()
        close_rec = close_tab(victim["tab_id"])
        thw.join(timeout=22)
        rec["wait_on_close"] = {
            "victim": victim,
            "close": close_rec,
            "close_dt_s": round(time.time() - t_close0, 4),
            "wait": wait_rec.get("rec"),
            "wait_error": err_code(wait_rec.get("rec") or {}),
            "wait_elapsed_s": round((wait_rec.get("ended") or time.time()) - t_wait0, 4),
        }
        created["tabs"] = [t for t in created["tabs"] if t != victim["tab_id"]]
        created["agents"] = [a for a in created.get("agents") or [] if a.get("name") != victim["name"]]
        save_created()
        dump("wait-on-close.json", rec["wait_on_close"])
    dump("events.json", rec)
    return rec


def phase_flags():
    rec = {}
    pane = (created.get("_shell_env") or {}).get("pane_id")
    tab = (created.get("_shell_env") or {}).get("tab_id")
    if not pane:
        trec, pane, tab = tab_create("p090-shell-flags")
        rec["tab"] = {"pane": pane, "tab": tab, "exit": trec["exit"]}
        time.sleep(0.6)
        created["_shell_env"] = {"pane_id": pane, "tab_id": tab}
        save_created()
    script = str(BASE / "research/probes-0.9.0/grok_flags_runner.sh")
    os.chmod(script, 0o755)
    run = cli(["pane", "run", pane, "bash", script], timeout=30)
    rec["run"] = {"exit": run["exit"], "dt_s": run["dt_s"], "stdout": (run["stdout"] or "")[:400], "stderr": (run["stderr"] or "")[:400]}
    w = cli(["pane", "wait-output", pane, "--match", "FLAGS_DONE", "--timeout", "900000"], timeout=910)
    rec["wait"] = {"exit": w["exit"], "dt_s": w["dt_s"], "error": err_code(w), "stdout_head": (w["stdout"] or "")[:800]}
    rec["read"] = cli(["pane", "read", pane, "--source", "recent", "--lines", "80"])
    dump("flags-launch.json", rec)
    return rec


def phase_cleanup():
    closed = []
    for tab in list(created.get("tabs") or []):
        if tab in KEEP_TABS:
            closed.append({"tab": tab, "skipped": True})
            continue
        rec = close_tab(tab)
        closed.append({"tab": tab, "exit": rec.get("exit"), "error": err_code(rec), "dt_s": rec.get("dt_s"), "stderr": (rec.get("stderr") or "")[:300]})
    dump("cleanup.json", closed)
    return closed


def main():
    phases = sys.argv[1:] or ["all"]
    if "all" in phases:
        phases = ["spawn", "env", "turn", "delivery", "claude", "events", "cleanup"]
    results = {
        "when": datetime.now(timezone.utc).isoformat(),
        "herdr": "0.9.0",
        "protocol": 22,
        "orch_pane": ORCH_PANE,
        "orch_tab": ORCH_TAB,
        "phases": phases,
    }
    dump("live-start.json", results)
    kept = []
    if CREATED_PATH.exists():
        try:
            kept = json.loads((OUT / "kept.json").read_text()) if (OUT / "kept.json").exists() else []
        except Exception:
            kept = []
    flag_thread = None
    stream_thread = None
    for ph in phases:
        print(f"PHASE {ph} start", flush=True)
        try:
            if ph == "spawn":
                kept = phase_spawn()
                results["spawn_kept"] = [k["name"] for k in kept]
            elif ph == "env":
                results["env"] = phase_env(kept)
                flag_thread = threading.Thread(target=phase_flags, name="flags", daemon=False)
                flag_thread.start()
                stream_thread = threading.Thread(
                    target=lambda: sock_subscribe_stream(
                        [{"type": "pane.agent_status_changed", "pane_id": ORCH_PANE}],
                        30,
                        "stream-30s-orch",
                    ),
                    name="stream30",
                    daemon=False,
                )
                stream_thread.start()
            elif ph == "turn":
                results["turn_keys"] = list((phase_turn(kept) or {}).keys())
            elif ph == "delivery":
                results["delivery_keys"] = list((phase_delivery(kept) or {}).keys())
            elif ph == "claude":
                results["claude_final"] = (phase_claude() or {}).get("final_status")
            elif ph == "events":
                results["events_keys"] = list((phase_events(kept) or {}).keys())
            elif ph == "flags":
                results["flags"] = phase_flags()
            elif ph == "cleanup":
                if flag_thread is not None:
                    print("joining flags thread", flush=True)
                    flag_thread.join(timeout=900)
                    results["flags_thread_alive"] = flag_thread.is_alive()
                if stream_thread is not None:
                    stream_thread.join(timeout=35)
                results["cleanup"] = phase_cleanup()
            else:
                results.setdefault("unknown_phases", []).append(ph)
            print(f"PHASE {ph} done", flush=True)
        except Exception as e:
            results.setdefault("errors", []).append({"phase": ph, "error": repr(e)})
            dump(f"phase-{ph}-error.json", {"error": repr(e)})
            print(f"PHASE {ph} ERROR {e!r}", flush=True)
    dump("live-results.json", results)
    print("LIVE_PROBE_DONE")
    print(json.dumps({k: v for k, v in results.items() if k != "turn"}, indent=2, default=str)[:3000])


if __name__ == "__main__":
    main()
