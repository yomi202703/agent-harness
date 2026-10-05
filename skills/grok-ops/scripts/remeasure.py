#!/usr/bin/env python3
"""Admission suite for a grok release: measure what client.py relies on.

Run it before moving client.TESTED_VERSION; with `--live --admit` a full pass
records the build in client.state_dir()/admitted.json. Every check is one fact
the client builds on; a failing check names the fact and the client code that
depends on it. Local checks make no model call; `--live` adds runs that spend
the owner's Grok Build allowance (four short single turns at the pinned effort).

    python3 remeasure.py            # version, flag surface, effort menu, inspect, models
    python3 remeasure.py --live     # also the envelope, both schema routes, tool binding, depth 0

Prints one line per check and a JSON report with --json. Exit 0 when every
check passed, 1 otherwise. A live run that ends in the account's usage limit
fails the live checks by name: it is not a pass and not a measurement. Facts
and their dates go to ../reference/grok-manual.md by hand, from this output.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as gx  # noqa: E402

RESULTS = []


def check(name, ok, detail="", relies=""):
    RESULTS.append({"check": name, "ok": bool(ok), "detail": detail, "relies": relies})
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""), flush=True)
    return ok


def run(argv, *, cwd=None, timeout=120):
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


# ---- local: no model call ------------------------------------------------------------

def local_checks(bin, cwd):
    try:
        version = gx.probe_version(bin)
    except gx.GrokOpsError as exc:
        check("version", False, str(exc), "client.check_version")
        return None
    check("version", version == gx.TESTED_VERSION, f"{version} (tested {gx.TESTED_VERSION})",
          "client.TESTED_VERSION")

    code, out, _ = run([bin, "--help"])
    for flag in ("-p, --single", "--tools <TOOLS>", "--disallowed-tools <TOOLS>", "--deny <RULE>",
                 "--json-schema <SCHEMA>", "--output-format <OUTPUT_FORMAT>", "--reasoning-effort <EFFORT>",
                 "--cwd <CWD>", "--max-turns <N>", "-r, --resume"):
        check(f"help names {flag.split()[0].rstrip(',')}", code == 0 and flag in out, "",
              "client.single_argv")
    check("help documents --effort as the alias", "[aliases: --effort]" in out, "", "client.single_argv")

    # The effort menu is checked by the CLI before any API call: exit 1 with a
    # JSON error naming the set, which is what client.EFFORTS mirrors.
    started = time.time()
    code, out, err = run([bin, "-p", "x", "--effort", "none", "--output-format", "json", "-m", gx.MODEL],
                         cwd=cwd, timeout=60)
    menu = ", ".join(gx.EFFORTS)
    try:
        gx.outcome(code, out, err)
        refused = None
    except gx.GrokOpsError as exc:
        refused = exc
    check("effort menu refused locally", refused is not None and refused.kind == "argument" and menu in out,
          f"exit {code} in {time.time() - started:.1f}s: {out.strip()[:120]}", "client.EFFORTS, client.outcome")

    code, out, _ = run([bin, "models"], timeout=60)
    check("models lists the pinned model as default", code == 0 and f"{gx.MODEL} (default)" in out,
          out.strip().splitlines()[-1] if out.strip() else "", "client.MODEL")

    try:
        data = gx.inspect(cwd, bin=bin)
        check("inspect --json parses and agrees on the version", data.get("grokVersion") == version,
              f"grokVersion={data.get('grokVersion')!r} projectTrusted={data.get('projectTrusted')!r}",
              "client.inspect")
    except gx.GrokOpsError as exc:
        check("inspect --json parses", False, str(exc), "client.inspect")
    return version


# ---- live: spends allowance ---------------------------------------------------------

COUNT_SCHEMA = {"type": "object",
                "properties": {"result": {"type": "string"}, "tools_list": {"type": "string"},
                               "tools_count": {"type": "integer"}},
                "required": ["result", "tools_list", "tools_count"]}
COUNT_PROMPT = ("Reply with result 'ok'. Also list the exact names of every tool you can call into "
                "tools_list, comma separated, and their number into tools_count. Call no tool.")


def live_checks(bin, cwd):
    def attempt(name, relies, **kw):
        try:
            return gx.run_single(**kw, cwd=cwd, bin=bin, timeout=300)
        except gx.GrokOpsError as exc:
            check(name, False, f"{exc.kind}: {exc.message[:160]}", relies)
            return None

    # 1. the envelope on the text route
    run1 = attempt("envelope: text route", "client.outcome", prompt="Reply with the single word ok.",
                   max_turns=1)
    if run1 is None:
        return
    check("envelope: text route", isinstance(run1.payload, str) and run1.session_id is not None,
          f"keys {sorted(run1.envelope)}", "client.outcome")

    # 2. a tool-free job on the schema route reads structuredOutput
    run2 = attempt("envelope: schema route", "client.route_for, client.outcome",
                   prompt="Return the word ok in the field answer.", tool_free=True,
                   schema={"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]},
                   max_turns=1)
    if run2 is not None:
        check("envelope: schema route", run2.envelope.get("structuredOutput") is not None,
              f"structuredOutput={run2.envelope.get('structuredOutput')!r}", "client.route_for")

    # 3. a bound allow-list: tools_count == len(tools) + ALWAYS_RESIDENT
    tools = ("read_file", "grep")
    run3 = attempt("tools bind by count", "client.FILTER_NAMES, client.ALWAYS_RESIDENT",
                   prompt=COUNT_PROMPT, tools=tools, schema=COUNT_SCHEMA)
    if run3 is not None:
        n = run3.payload.get("tools_count")
        check("tools bind by count", n == len(tools) + gx.ALWAYS_RESIDENT,
              f"tools_count={n!r} list={str(run3.payload.get('tools_list'))[:120]}",
              "client.FILTER_NAMES, client.ALWAYS_RESIDENT")
        check("depth 0: no spawn tool", "spawn_subagent" not in str(run3.payload.get("tools_list")).lower(),
              "", "client.DEPTH0_ARGS")

    # 4. depth 0 without a tool list
    run4 = attempt("depth 0 without --tools", "client.DEPTH0_ARGS", prompt=COUNT_PROMPT, schema=COUNT_SCHEMA)
    if run4 is not None:
        check("depth 0 without --tools", "spawn_subagent" not in str(run4.payload.get("tools_list")).lower(),
              f"tools_count={run4.payload.get('tools_count')!r}", "client.DEPTH0_ARGS")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bin", default="grok")
    parser.add_argument("--live", action="store_true", help="also run the checks that spend allowance")
    parser.add_argument("--admit", action="store_true", help="with --live: record a full pass as admitted")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="grok-ops-remeasure-") as cwd:
        version = local_checks(args.bin, cwd)
        if args.live and version is not None:
            live_checks(args.bin, cwd)
    ok = all(r["ok"] for r in RESULTS)
    if args.json:
        print(json.dumps({"version": version, "live": args.live, "ok": ok, "checks": RESULTS}, indent=1))
    if args.admit:
        if ok and args.live and version:
            gx.admit(version, {"when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "checks": len(RESULTS)})
            print(f"admitted {version}")
        else:
            print("NEXT: --admit records only a full --live pass; nothing was admitted", file=sys.stderr)
    if not ok:
        failed = [r["check"] for r in RESULTS if not r["ok"]]
        print(f"ERROR: {len(failed)} check(s) failed: {', '.join(failed)}", file=sys.stderr)
        print("NEXT: each FAIL line names the client code that relies on the fact; measure, then change "
              "the client or the manual, never a caller", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
