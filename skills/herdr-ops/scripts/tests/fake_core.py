"""The fake herdr's behaviour, callable: `main(argv, env, out, err, sleep)` returns the exit code.

The executable fake (tests/fake_herdr.py `FakeHerdr.bin`) runs this as a real
process for tests whose assertion is about the herdr process boundary; tests of
logic install `fake_herdr.runner` as `_common._herdr_process` and call it here.
Imports nothing from the tests package, so the executable can load it alone.
"""
import json, os, sys, fcntl, time, subprocess, shlex, re
from pathlib import Path


def main(argv, env, out, err, sleep=time.sleep):
    script = env["FAKE_HERDR_SCRIPT"]
    log = env["FAKE_HERDR_LOG"]
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(argv) + "\n")
    # herdr 0.9.0 refuses an agent argument holding a control character before it
    # looks at the pane (f-ah-20261009-161132; probes in _start.argv_safe).
    if argv[:2] == ["agent", "start"] and "--" in argv and any(
            ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for arg in argv[argv.index("--") + 1:] for ch in arg):
        out.write(json.dumps({"error": {"code": "invalid_agent_argument",
            "message": "agent arguments cannot be encoded safely for the target shell"}, "id": "cli:agent:start"}) + "\n")
        return 1
    # A launch: `pane run <pane> /bin/sh <script>` whose script execs the agent.
    launch_argv = None
    if argv[:2] == ["pane", "run"] and len(argv) == 4 and argv[3].startswith("/bin/sh "):
        words = shlex.split(argv[3])
        if len(words) == 2 and os.path.isfile(words[1]):
            body = Path(words[1]).read_text(encoding="utf-8")
            if body.startswith("#!/bin/sh\nexec "):
                launch_argv = shlex.split(body[len("#!/bin/sh\nexec "):])
    launches_path = script + ".launches.json"
    def launches():
        return json.loads(Path(launches_path).read_text()) if os.path.exists(launches_path) else {}
    def save_launches(value):
        Path(launches_path).write_text(json.dumps(value))
    # The text a call puts in front of the agent: a launch names its brief file.
    text = (launch_argv or argv or [""])[-1]
    named = re.match(r"Read the file `([^`]+)` now", text) if launch_argv else None
    if named and os.path.isfile(named[1]):
        text = Path(named[1]).read_text(encoding="utf-8")
    def pane_of(call):
        return call[call.index("--pane") + 1] if "--pane" in call else None
    def process_answer(pane, launch, pid=None):
        if launch:
            proc = {"argv": launch["argv"], "argv0": launch["argv"][0], "cmdline": " ".join(launch["argv"]),
                    "cwd": "/tmp", "name": launch["argv"][0], "pid": pid if pid is not None else launch["pid"]}
            procs, group = [proc], proc["pid"]
        else:
            procs, group = [{"argv": ["-zsh"], "argv0": "zsh", "cmdline": "-zsh", "cwd": "/tmp", "name": "zsh",
                             "pid": 1}], 1
        return json.dumps({"id": "cli:pane:process_info", "result": {"type": "pane_process_info",
            "process_info": {"foreground_process_group_id": group, "foreground_processes": procs,
                             "pane_id": pane, "shell_pid": 1}}}) + "\n"
    def agent_answer(pane, launch, name=None, cmd_id="cli:agent:get"):
        agent = {"agent": launch["argv"][0], "agent_status": "working", "pane_id": pane, "tab_id": "w8T:tR",
                 "workspace_id": "w8T", **({"name": name} if name else {})}
        return json.dumps({"id": cmd_id, "result": {"type": "agent_info", "agent": agent}}) + "\n"
    def default(call):
        """What the double answers unscripted for a launched (or idle) pane."""
        known = {p: l for p, l in launches().items() if l.get("visible", True)}
        if launch_argv is not None:
            return {}
        if call[:2] == ["pane", "process-info"]:
            return {"stdout": process_answer(pane_of(call), known.get(pane_of(call)))}
        if call[:2] == ["agent", "rename"] and len(call) == 4 and call[2] in known:
            state = launches()
            state[call[2]]["name"] = call[3]
            save_launches(state)
            return {"stdout": agent_answer(call[2], known[call[2]], call[3], "cli:agent:rename")}
        if call[:2] == ["agent", "get"] and len(call) == 3:
            for pane, launch in known.items():
                if call[2] in (pane, launch.get("name")):
                    return {"stdout": agent_answer(pane, launch, launch.get("name"))}
            # A pane nothing was launched in holds no agent, as herdr says of an idle shell.
            return {"stdout": json.dumps({"id": "cli:agent:get", "error": {
                "code": "agent_not_found", "message": f"agent not found: {call[2]}"}}) + "\n", "exit": 1}
        return None
    # A killed waiter's CLI child can briefly overlap its successor. Serialize
    # the scripted responses so the double cannot fabricate torn-state errors.
    with open(script + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(script, "r", encoding="utf-8") as fh:
            entries = json.load(fh)
        def take(call):
            for entry in entries:
                prefix = entry["match"]
                count = entry.get("count", 1)
                if "launched" in entry and pane_of(call) not in launches():
                    continue
                if call[: len(prefix)] == prefix and count != 0:
                    if count > 0:
                        entry["count"] = count - 1
                    return entry
            return None
        entry = take(argv)
        if entry is None:
            entry = default(argv)
        # A launch carries the brief (by its file) as its last argument: the first
        # delivery to that pane. Scripts describe deliveries as `agent prompt
        # <pane>` entries, so that entry answers for the brief too.
        delivery = None
        if entry is not None and launch_argv is not None and entry.get("exit", 0) == 0:
            delivery = take(["agent", "prompt", argv[2]])
            if delivery is None or delivery.get("exit", 0) == 0:
                state = launches()
                state[argv[2]] = {"argv": launch_argv, "pid": entry.get("pid", 4242),
                                  "visible": entry.get("launch", True)}
                save_launches(state)
        if entry is not None:
            with open(script, "w", encoding="utf-8") as fh:
                json.dump(entries, fh)
            lock.close()
            for item in (entry, delivery):
                if item is None:
                    continue
                sleep(item.get("sleep", 0))
                if item.get("shell"):
                    capture = "import os,json; print(json.dumps({k:os.environ.get(k) for k in " + repr(item["shell"]) + "}))"
                    command = argv[3] + "; " + shlex.quote(sys.executable) + " -c " + shlex.quote(capture)
                    proc = subprocess.run(["/bin/zsh", "-c", command], capture_output=True, text=True, env=dict(env))
                    with open(script + ".shell-output", "w") as fh:
                        fh.write(proc.stdout)
                if item.get("pane_output"):
                    with open(script + ".shell-output") as fh:
                        output = fh.read()
                    out.write(json.dumps({"result": {"type": "pane_read", "read": {"text": output}}}) + "\n")
                    return 0
                if item.get("apply_answer"):
                    answer_id = re.search(r"Answer id: (\w+)", text)[1]
                    path = Path(script + ".answers.json")
                    applied = json.loads(path.read_text()) if path.exists() else {"applied": [], "acknowledged": []}
                    applied["acknowledged" if answer_id in applied["applied"] else "applied"].append(answer_id)
                    path.write_text(json.dumps(applied))
                if item is delivery and item.get("exit", 0) != 0:
                    # The brief was refused: the start fails the way the prompt would have.
                    out.write(item.get("stdout", ""))
                    err.write(item.get("stderr", ""))
                    return item["exit"]
                if "publish_report" in item or "append_status" in item:
                    # Simulate the worker's brief protocol, not herdr output.
                    report = Path(item["report"] if "report" in item else re.search(r"Write your report to (\S+) by writing", text)[1])
                    report.parent.mkdir(parents=True, exist_ok=True)
                    if "append_status" in item:
                        with Path(str(report) + ".status").open("a") as fh:
                            fh.write(item["append_status"] + "\n")
                    if "publish_report" in item:
                        tmp = Path(str(report) + ".tmp")
                        tmp.write_text(item["publish_report"])
                        tmp.replace(report)
            if entry.get("as_launched") and argv[:2] == ["agent", "get"] and argv[2] in launches():
                # The scripted view, with the kind the pane's launch execs.
                shown = json.loads(entry["stdout"])
                shown["result"]["agent"]["agent"] = launches()[argv[2]]["argv"][0]
                entry["stdout"] = json.dumps(shown) + "\n"
            if "launched" in entry:
                # process-info as herdr 0.9.0 lists a launched agent (measured
                # 2026-10-09): argv0 the kind, the script's arguments as separate
                # argv elements, its pid the foreground group.
                entry["stdout"] = process_answer(pane_of(argv), launches()[pane_of(argv)], entry["launched"])
            out.write(entry.get("stdout", ""))
            err.write(entry.get("stderr", ""))
            return entry.get("exit", 0)
        out.write(json.dumps({"id": "fake", "error": {"code": "fake_no_match", "message": " ".join(argv)}}) + "\n")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ, sys.stdout, sys.stderr))
