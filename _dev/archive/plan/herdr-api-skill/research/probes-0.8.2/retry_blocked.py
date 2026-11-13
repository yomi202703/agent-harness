#!/usr/bin/env python3
"""Retry agent_blocked after cycling Claude off auto mode; cleaner wait-on-close."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

OUT = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.8.2/live")
RESTORE = "w8T:t1"


def cli(args, timeout=60):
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


def status(name):
    g = cli(["agent", "get", name])
    js = parse_json(g["stdout"]) or {}
    ag = (js.get("result") or {}).get("agent") or {}
    return ag.get("agent_status"), ag


def wait_until(name, states, timeout_ms):
    args = ["agent", "wait", name]
    for s in states:
        args.extend(["--until", s])
    args.extend(["--timeout", str(timeout_ms)])
    return cli(args, timeout=timeout_ms / 1000 + 5)


def read_text(name, lines=60):
    r = cli(["agent", "read", name, "--source", "recent", "--lines", str(lines)])
    return r["stdout"] or ""


def main():
    out = {"when": time.time()}
    name = "p082-claude1"
    st, ag = status(name)
    out["claude_start_status"] = st
    wait_until(name, ["idle", "done", "blocked"], 30000)
    # cycle permission mode up to 4 times until 'auto mode on' disappears
    cycles = []
    for i in range(4):
        text = read_text(name, 40)
        auto = "auto mode on" in text.lower()
        cycles.append({"i": i, "auto": auto, "tail": text[-400:]})
        if not auto:
            break
        sk = cli(["agent", "send-keys", name, "shift+tab"])
        cycles[-1]["send_exit"] = sk["exit"]
        time.sleep(0.4)
    out["mode_cycles"] = cycles
    text = read_text(name, 40)
    out["mode_after_cycle"] = text[-500:]
    # prompt a command that typically needs approval: write outside cwd
    prompt = (
        "Using your Bash tool, run exactly: echo HERDR_BLOCK2 > /tmp/herdr-block2-082.txt && cat /tmp/herdr-block2-082.txt. "
        "Do not skip or auto-approve any permission dialog. If a dialog appears, wait."
    )
    pr = cli(["agent", "prompt", name, prompt], timeout=20)
    out["prompt"] = {"exit": pr["exit"], "error": err_code(pr), "dt": pr["dt_s"], "stdout_head": (pr["stdout"] or "")[:400]}
    w = wait_until(name, ["blocked"], 40000)
    out["wait_blocked"] = {"exit": w["exit"], "error": err_code(w), "dt": w["dt_s"], "stdout_head": (w["stdout"] or "")[:400]}
    st, ag = status(name)
    out["status_after_wait"] = st
    out["explain"] = cli(["agent", "explain", name, "--json"])
    out["read"] = cli(["agent", "read", name, "--source", "recent", "--lines", "80"])
    # prompt while maybe-blocked
    pr2 = cli(["agent", "prompt", name, "REJECT_IF_BLOCKED"], timeout=15)
    out["prompt_while"] = {
        "exit": pr2["exit"],
        "error": err_code(pr2),
        "dt": pr2["dt_s"],
        "stdout_head": (pr2["stdout"] or "")[:700],
        "stderr_head": (pr2["stderr"] or "")[:700],
    }
    # deny
    sk = cli(["agent", "send-keys", name, "esc"])
    out["esc"] = {"exit": sk["exit"], "dt": sk["dt_s"]}
    w2 = wait_until(name, ["idle", "done"], 20000)
    st2, _ = status(name)
    out["after_esc"] = {"wait_exit": w2["exit"], "wait_error": err_code(w2), "status": st2}
    if st2 == "blocked":
        cli(["agent", "send-keys", name, "esc"])
        wait_until(name, ["idle", "done", "blocked"], 10000)
        st2, _ = status(name)
        out["after_esc2"] = st2

    # cleaner wait-on-close: g3, long timeout, then close
    wait_rec = {}

    def _wait():
        wait_rec["t0"] = time.time()
        wait_rec["rec"] = cli(
            ["agent", "wait", "p082-g3", "--until", "working", "--timeout", "60000"],
            timeout=65,
        )
        wait_rec["ended"] = time.time()

    th = threading.Thread(target=_wait, daemon=True)
    t0 = time.time()
    th.start()
    time.sleep(0.3)
    t_close = time.time()
    close = cli(["tab", "close", "w8T:tD"])
    th.join(timeout=30)
    out["wait_on_close_g3"] = {
        "close_exit": close["exit"],
        "close_dt_s": round(time.time() - t_close, 4),
        "close_error": err_code(close),
        "wait": wait_rec.get("rec"),
        "wait_error": err_code(wait_rec.get("rec") or {}),
        "wait_elapsed_s": round((wait_rec.get("ended") or time.time()) - t0, 4),
        "wait_after_close_s": round((wait_rec.get("ended") or time.time()) - t_close, 4),
    }
    cli(["tab", "focus", RESTORE])
    (OUT / "retry-blocked.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    print(json.dumps({
        "auto_cycles": cycles,
        "status_after_wait": st,
        "prompt_while_error": out["prompt_while"]["error"],
        "after_esc": out["after_esc"],
        "wait_on_close_g3": {
            "wait_error": out["wait_on_close_g3"]["wait_error"],
            "wait_elapsed_s": out["wait_on_close_g3"]["wait_elapsed_s"],
            "wait_after_close_s": out["wait_on_close_g3"]["wait_after_close_s"],
            "close_dt_s": out["wait_on_close_g3"]["close_dt_s"],
        },
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
