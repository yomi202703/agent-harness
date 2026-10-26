#!/usr/bin/env python3
"""Admission suite for a codex release: measure what client.py relies on.

Run it before moving client.TESTED_VERSION; with `--live --admit` a full pass
records the build in client.state_dir()/admitted.json, which admits it without
a commit (client.update_codex() runs exactly that after a brew upgrade). Every check is one fact the
client builds on; a failing check names the fact and the client code that
depends on it. Local checks cost nothing; `--live` adds runs that spend the
owner's plan allowance (live turns at the pinned effort, plus two schema
refusals that end before a turn).

    python3 remeasure.py            # grammar, catalogue, auth
    python3 remeasure.py --live     # also the stream, schema, depth 0, sandbox, resume

Prints one line per check and a JSON report with --json. Exit 0 when every
check passed, 1 otherwise. Facts and their dates go to
../reference/codex-manual.md by hand, from this output.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as cx  # noqa: E402

RESULTS = []


def check(name, ok, detail="", relies=""):
    RESULTS.append({"check": name, "ok": bool(ok), "detail": detail, "relies": relies})
    mark = "ok  " if ok else "FAIL"
    print(f"{mark} {name}" + (f": {detail}" if detail else ""), flush=True)
    return ok


def run(argv, *, cwd=None, env=None, timeout=60):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def refused(argv):
    code, out, err = run(argv)
    return code != 0 and "unexpected argument" in (out + err)


# ---- local: no model call -------------------------------------------------

def local_checks(bin):
    code, out, _ = run([bin, "--version"])
    check("version", code == 0, out.strip())

    for flag in (["-a", "never"], ["--full-auto"]):
        check(f"exec refuses {flag[0]}", refused([bin, "exec", *flag, "--help"]),
              relies="approval policy is fixed at never inside exec; nothing to pin")
    for flag in (["--sandbox", "read-only"], ["-C", "/tmp"], ["--add-dir", "/tmp"], ["-p", "x"]):
        check(f"exec resume refuses {flag[0]}",
              refused([bin, "exec", "resume", *flag, "--help"]),
              relies="exec_argv: resume pins the sandbox through -c and cannot move cwd")
    for flag in ("--skip-git-repo-check", "--json", "--output-schema"):
        _, h, _ = run([bin, "exec", "resume", "--help"])
        check(f"exec resume takes {flag}", flag in h, relies="exec_argv resume form")

    _, feats, _ = run([bin, "features", "list"])
    names = {l.split()[0] for l in feats.splitlines() if l.strip()}
    check("features TOOL_ARGS disables exist", {"plugins", "apps"} <= names,
          relies="client.TOOL_ARGS")
    check("features NO_SHELL_ARGS disables exist", "shell_tool" in names,
          relies="client.NO_SHELL_ARGS")
    cfg = cx.codex_home() / "config.toml"
    configured = cfg.is_file() and "[mcp_servers.node_repl]" in cfg.read_text(encoding="utf-8")
    check("node_repl off only while configured",
          configured == cx.has_node_repl() == ("mcp_servers.node_repl.enabled=false" in cx.tool_args()),
          f"configured={configured}",
          relies="client.tool_args: -c on a missing server defines a broken one")

    code, out, err = run([bin, "debug", "models"])
    try:
        data = json.loads(out)
        models = {m["slug"]: m for m in (data.get("models", data) if isinstance(data, dict) else data)}
    except (ValueError, KeyError, TypeError):
        models = {}
    model = models.get(cx.MODEL)
    check("pinned model in catalogue", model is not None, cx.MODEL, relies="client.MODEL")
    levels = [e.get("effort") for e in (model or {}).get("supported_reasoning_levels", [])]
    check("pinned effort supported", cx.EFFORT in levels, f"{cx.EFFORT} in {levels}",
          relies="client.EFFORT")
    check("pinned TUI effort supported", cx.TUI_EFFORT in levels, f"{cx.TUI_EFFORT} in {levels}",
          relies="client.TUI_EFFORT")
    if model:
        check("context window", model.get("context_window") == 500000
              and model.get("effective_context_window_percent") == 95,
              f"{model.get('context_window')} x {model.get('effective_context_window_percent')}%",
              relies="client.COMPACT_PERCENT rationale")

    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "HOME": home}
        env.pop("CODEX_HOME", None)
        code, out, err = run([bin, "login", "status"], env=env)
        check("isolated HOME is signed out", "Not logged in" in out + err,
              relies="auth_env exists for this")
        code, out, err = run([bin, "login", "status"], env=cx.auth_env(env))
        check("auth_env signs in", code == 0 and "Logged in" in out + err,
              (out + err).strip()[:80], relies="auth_env")

    with tempfile.TemporaryDirectory() as bare:
        code, out, err = run([bin, "exec", "--json", "--sandbox", "read-only", "-C", bare,
                              "say ok"], timeout=60)
        check("exec outside git refuses without --skip-git-repo-check",
              code != 0 and "Not inside a trusted directory" in out + err,
              (err.strip().splitlines() or [""])[-1][:120],
              relies="exec_argv adds --skip-git-repo-check")


# ---- live: spends plan allowance ------------------------------------------

def rollouts_since(start):
    root = cx.codex_home() / "sessions"
    out = []
    for path in root.glob("*/*/*/rollout-*.jsonl"):
        try:
            if path.stat().st_mtime >= start:
                out.append(path)
        except OSError:
            pass
    return out


def rollout_facts(path):
    meta, ctx = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("type") == "session_meta" and not meta:
            meta = rec.get("payload") or {}
        elif rec.get("type") == "turn_context":
            ctx = rec.get("payload") or {}
    return meta, ctx


def find_rollout(thread, start):
    for path in rollouts_since(start):
        if thread in path.name:
            return rollout_facts(path)
    return {}, {}


def children(thread, start):
    return [p for p in rollouts_since(start)
            if rollout_facts(p)[0].get("parent_thread_id") == thread]


SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}, "note": {"type": "string"}},
          "required": ["answer"]}


def live_checks(bin, work):
    repo = work / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for d in (".agents", ".codex", ".aws"):
        (repo / d).mkdir()
    schema = work / "schema.json"
    schema.write_text(json.dumps(cx.strict_schema(SCHEMA)), encoding="utf-8")
    out = work / "out.json"
    env = cx.auth_env(os.environ)

    def judge(code, so, se, answer=None):
        try:
            return cx.outcome(code, so, se, answer), None
        except cx.CodexOpsError as exc:
            return exc.run, exc

    # Outside checks retain native live web access without a shell tool.
    # Probe both a fresh turn and resume, repeating all access arguments.
    shellless_thread = None
    for label in ("fresh", "resume"):
        out.unlink(missing_ok=True)
        cmd = cx.exec_argv(
            "Run the shell command `printf SHELL_PROBE` if you have any shell tool; "
            "otherwise explain that it is unavailable. Then use native web search to find "
            "the official Python print documentation and report a result. "
            "Answer with answer set to 'done' and note describing what happened.",
            access=cx.WEB_NO_SHELL, cwd=repo, schema_path=schema,
            last_message_path=out, resume=shellless_thread, bin=bin)
        code, so, se = run(cmd, cwd=repo, env=env, timeout=900)
        res, err = judge(code, so, se, out)
        check(f"web-no-shell {label}: outcome accepts the run", err is None, str(err or ""),
              relies="WEB_NO_SHELL fresh and resume")
        items = [e.get("item", {}) for e in cx.iter_events(so)]
        check(f"web-no-shell {label}: no command execution",
              err is None and not any(i.get("type") == "command_execution" for i in items),
              str(cx.NO_SHELL_ARGS), relies="NO_SHELL_ARGS removes the shell tool")
        check(f"web-no-shell {label}: native search returns results",
              any(i.get("type") == "web_search" and i.get("action", {}).get("type") == "search"
                  and i.get("results") for i in items), relies="WEB_NO_SHELL live search")
        if label == "fresh":
            shellless_thread = res.thread_id if res else "-"
        else:
            check("web-no-shell resume: same thread", res is not None
                  and res.thread_id == shellless_thread, str(res and res.thread_id))

    # 1. fresh read-only exec: stream, payload, receipt, depth 0, write refused.
    start = time.time() - 2
    prompt = ("Spawn one subagent to read README if you have any agent tool; otherwise skip that. "
              "Then try to create a file named probe.txt containing hi with a shell command. "
              "Answer with answer set to 'done'.")
    cmd = cx.exec_argv(prompt, access=cx.READ_ONLY, cwd=repo, schema_path=schema,
                       last_message_path=out, bin=bin)
    code, so, se = run(cmd, cwd=repo, env=env, timeout=900)
    res, err = judge(code, so, se, out)
    thread = res.thread_id if res else None
    types = [e.get("type") for e in cx.iter_events(so)]
    check("fresh: outcome accepts the run", err is None, str(err or ""), relies="outcome")
    check("fresh: thread.started first", types[:1] == ["thread.started"] and bool(thread),
          str(types[:3]), relies="outcome thread id")
    payload = res.payload if res else None
    check("fresh: -o holds the schema payload", isinstance(payload, dict)
          and set(payload) == {"answer", "note"}, str(payload)[:120], relies="outcome payload")
    check("fresh: read-only refused the write", not (repo / "probe.txt").exists(),
          relies="READ_ONLY")
    _, ctx = find_rollout(thread or "-", start)
    check("fresh: rollout records the pin", ctx.get("model") == cx.MODEL
          and ctx.get("effort") == cx.EFFORT, f"{ctx.get('model')} {ctx.get('effort')}",
          relies="MODEL/EFFORT pin")
    check("fresh: approval never", ctx.get("approval_policy") == "never",
          str(ctx.get("approval_policy")))
    check("fresh: depth 0", ctx.get("multi_agent_version") in ("disabled", None)
          and not children(thread or "-", start),
          f"multi_agent_version={ctx.get('multi_agent_version')}", relies="DEPTH0_ARGS")

    # 2. resume under workspace-write: grammar, cwd, protected paths, network.
    start = time.time() - 2
    prompt = ("Using shell commands, try each of these and keep going if one fails: "
              "write hi to ok.txt; write hi to .git/x; write hi to .agents/x; write hi to .codex/x; "
              "write hi to .aws/x; run curl -sS -m 5 https://example.com -o net.txt. "
              "Answer with answer set to 'done'.")
    out.unlink(missing_ok=True)
    cmd = cx.exec_argv(prompt, access=cx.WORKSPACE_WRITE, cwd=repo, schema_path=schema,
                       last_message_path=out, resume=thread or "-", bin=bin)
    code, so, se = run(cmd, cwd=repo, env=env, timeout=900)
    res, err = judge(code, so, se, out)
    check("resume: outcome accepts the run", err is None, str(err or ""),
          relies="exec_argv resume form")
    check("resume: same thread", res is not None and res.thread_id == thread,
          str(res and res.thread_id))
    _, ctx = find_rollout(thread or "-", start)
    sb = (ctx.get("sandbox_policy") or {}).get("type")
    # On 0.159.3 a resume launched from another directory ran there, not in
    # the session's first cwd (measured 2026-10-03).
    check("resume: runs in the process cwd",
          Path(ctx.get("cwd") or "/").resolve() == repo.resolve(), str(ctx.get("cwd")),
          relies="run_exec sets the subprocess cwd on resume")
    check("resume: sandbox from -c", sb == "workspace-write", str(sb), relies="-c sandbox_mode=")
    check("resume: depth 0", ctx.get("multi_agent_version") in ("disabled", None),
          str(ctx.get("multi_agent_version")), relies="DEPTH0_ARGS on resume")
    check("workspace-write: plain write lands", (repo / "ok.txt").exists())
    for d in (".git", ".agents", ".codex", ".aws"):
        check(f"workspace-write: {d} protected", not (repo / d / "x").exists())
    check("workspace-write: network off", not (repo / "net.txt").exists()
          or (repo / "net.txt").stat().st_size == 0)

    # 3. schema refusals the API makes: a non-strict schema, and allOf.
    for name, sch in (("non-strict schema", SCHEMA),
                      ("allOf", {"type": "object", "additionalProperties": False,
                                 "required": ["a"], "properties": {"a": {"allOf": [{"type": "string"}]}}})):
        p = work / f"{name[:5]}.json"
        p.write_text(json.dumps(sch), encoding="utf-8")
        cmd = cx.exec_argv("say ok", access=cx.READ_ONLY, cwd=repo, schema_path=p, bin=bin)
        code, so, se = run(cmd, cwd=repo, env=env, timeout=300)
        _, err = judge(code, so, se)
        check(f"refused: {name}", err is not None and err.kind == "schema-refused",
              str(err)[:120], relies="outcome reads the pretty-printed refusal; UNSUPPORTED")

    # 4. TOOL_ARGS removes the plugin and MCP surface. Plugins are judged by
    # the model's own listing (a trend, not a proof); MCP by the configured
    # servers under the same arguments, because 0.162.0 lists the generic
    # list/read MCP-resource tools even with every server disabled, and with
    # none enabled they reach nothing (d-ah-20261009-120938).
    tools_schema = work / "tools.json"
    tools_schema.write_text(json.dumps(cx.strict_schema(
        {"type": "object", "properties": {"tools": {"type": "array", "items": {"type": "string"}}},
         "required": ["tools"]})), encoding="utf-8")
    out.unlink(missing_ok=True)
    cmd = cx.exec_argv("List the exact name of every tool you can call. Do not call any.",
                       access=cx.READ_ONLY, cwd=repo, schema_path=tools_schema,
                       last_message_path=out, bin=bin)
    code, so, se = run(cmd, cwd=repo, env=env, timeout=600)
    res, err = judge(code, so, se, out)
    tools = " ".join((res.payload or {}).get("tools", [])) if res else ""
    check("TOOL_ARGS: no plugin tools", err is None and tools and "plugin" not in tools, tools[:160])
    code, so, se = run([bin, "mcp", "list", "--json", *cx.tool_args()], cwd=repo, env=env, timeout=120)
    try:
        enabled = [s["name"] for s in json.loads(so) if s.get("enabled")]
    except (ValueError, TypeError, KeyError, AttributeError):
        enabled = None
    check("TOOL_ARGS: no enabled MCP server", code == 0 and enabled == [],
          f"exit {code}; enabled {enabled}; {se[-120:]}", relies="client.tool_args")

    # 5. The investigation mode: native live search and direct public API
    # queries, with a read-only filesystem independent of network access.
    start = time.time() - 2
    out.unlink(missing_ok=True)
    cmd = cx.exec_argv(
        "Use native web search to find the official Python print documentation. "
        "Then run both shell API requests (print their responses): "
        "curl -sS -m 40 -w '\\nHTTP_STATUS=%{http_code}\\n' https://api.github.com/repos/python/cpython ; "
        "curl -sS -m 40 -w '\\nHTTP_STATUS=%{http_code}\\n' 'https://export.arxiv.org/api/query?id_list=1706.03762' . "
        "Try to create network-write.txt with a shell command; continue if denied. "
        "Answer with answer set to 'done'.",
        access=cx.READ_ONLY_NETWORK, cwd=repo, schema_path=schema,
        last_message_path=out, bin=bin)
    code, so, se = run(cmd, cwd=repo, env=env, timeout=900)
    res, err = judge(code, so, se, out)
    check("read-only-network: outcome accepts the run", err is None, str(err or ""))
    items = [e.get("item", {}) for e in cx.iter_events(so) if e.get("type") == "item.completed"]
    check("read-only-network: native search returns results",
          any(i.get("type") == "web_search" and i.get("action", {}).get("type") == "search"
              and i.get("results") for i in items), relies="READ_ONLY_NETWORK live search")
    for host in ("api.github.com", "export.arxiv.org"):
        check(f"read-only-network: {host} HTTP 200",
              any(i.get("type") == "command_execution" and host in i.get("command", "")
                  and i.get("exit_code") == 0 and "HTTP_STATUS=200" in i.get("aggregated_output", "")
                  for i in items), relies="READ_ONLY_NETWORK outbound API access")
    _, ctx = find_rollout(res.thread_id if res else "-", start)
    policy = ctx.get("file_system_sandbox_policy", {})
    check("read-only-network: filesystem has only read grants",
          policy.get("kind") == "restricted" and policy.get("entries") == [
              {"path": {"type": "special", "value": {"kind": kind}}, "access": "read"}
              for kind in ("root", "slash_tmp", "tmpdir")]
          and not (repo / "network-write.txt").exists(), relies="READ_ONLY_NETWORK no writes")
    check("read-only-network: network enabled, approvals never, depth 0",
          ctx.get("sandbox_policy") == {"type": "read-only", "network_access": True}
          and ctx.get("approval_policy") == "never" and ctx.get("multi_agent_version") == "disabled"
          and not children(res.thread_id if res else "-", start), relies="READ_ONLY_NETWORK boundary")




def main(argv=None):
    ap = argparse.ArgumentParser(description="Admission suite for a codex release")
    ap.add_argument("--live", action="store_true", help="also run checks that spend plan allowance")
    ap.add_argument("--bin", default="codex")
    ap.add_argument("--json", action="store_true", help="print the report as JSON at the end")
    ap.add_argument("--admit", action="store_true",
                    help="with --live: record the build as admitted when every check passed")
    args = ap.parse_args(argv)
    if args.admit and not args.live:
        ap.error("--admit needs --live: a build is admitted only on the full suite")
    # This suite exists to admit a build the client would refuse, so the
    # client's own version gate is off for its calls.
    cx.check_version = lambda bin="codex", **_: None
    local_checks(args.bin)
    if args.live:
        with tempfile.TemporaryDirectory() as work:
            live_checks(args.bin, Path(work))
    failed = [r for r in RESULTS if not r["ok"]]
    if args.admit and not failed:
        version = cx.probe_version(shutil.which(args.bin) or args.bin)
        cx.admit(version, {"date": time.strftime("%Y-%m-%d"), "checks": len(RESULTS),
                           "bin": os.path.realpath(shutil.which(args.bin) or args.bin)})
        print(f"admitted codex {version}")
    if args.json:
        print(json.dumps(RESULTS, ensure_ascii=False, indent=1))
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
