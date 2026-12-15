from __future__ import annotations

import os
from pathlib import Path
import shlex
import time

import investigate as I
import investigation_links
import investigation_states as states
import work_marks

BROUGHT_BACK, PASSED_OVER, REFUSED = "brought back", "passed over", "refused"
MESSAGE = ("Your process ended and you have been resumed. Work that was cut short is to be checked and "
           "carried on.")
HERDR_TIMEOUT_S = 15


def over_reason(root: Path, name: str, status: dict) -> str | None:
    if status.get("state") == "failed":
        return "its start failed"
    if not states.over(root, name, status):
        return None
    if status.get("agent_state") == "ended":
        return "it is over, as its agent state is ended"
    if (I.run_path(root, name) / I.investigation_lock.ENDING).exists():
        return "it is over, as it is ending"
    return "it is over, as the work of its idea row is over"


def ledger_entry(herdr: dict) -> dict | None:
    C, _, _ = I.herdr_modules()
    if not herdr.get("ledger"):
        return None
    saved = C.load_ledger(herdr["ledger"]) or {}
    return next((e for e in saved.get("created", []) if e.get("attempt_id") == herdr.get("attempt_id")), None)


def unavailable(entry: dict) -> str | None:
    C, _, F = I.herdr_modules()
    import _start as S
    pane = entry.get("pane_id")
    if not pane:
        return "its ledger entry names no pane"
    listed = C.run_herdr(["pane", "get", pane], HERDR_TIMEOUT_S)
    if F.observation(listed) == F.WORKER_GONE:
        return f"its pane {pane} is gone"
    found = ((listed.get("json") or {}).get("result") or {}).get("pane") or {}
    call = S.process_info(pane)
    info = ((call.get("json") or {}).get("result") or {}).get("process_info")
    if listed.get("exit") != 0 or call.get("exit") != 0 or not found or info is None:
        raise I.Refused(f"herdr did not say what pane {pane} holds: {listed['json']} {call['json']}")
    if found.get("tab_id") != entry.get("tab_id"):
        return f"its pane {pane} is in another tab than the one its ledger entry names"
    if any(S.agent_process(p) for p in info.get("foreground_processes") or []):
        return f"its pane {pane} holds an agent"
    return None


def lacking(entry: dict) -> str | None:
    _, P, _ = I.herdr_modules()
    import _turn
    kind = entry.get("kind")
    if kind not in ("claude", "codex"):
        return f"its agent is {kind}, and only a Claude Code or Codex agent is brought back"
    session = P.entry_session(entry)
    if kind == "codex":
        if not (isinstance(entry.get("codex_thread"), str) and entry["codex_thread"].strip()):
            return "its ledger entry of kind codex records no codex_thread"
        if not (session and session.get("agent") == "codex" and entry.get("pane_id")):
            return "its ledger entry records no codex session or no pane"
    elif not P.claude_session(session, entry.get("pane_id")):
        return "its ledger entry records no agent_session"
    if not entry.get("launch_script") or not entry.get("launch_line"):
        return "its ledger entry records no launch_script"
    if P.predates_reboot(entry):
        return "its ledger entry predates a reboot, after which the pane is not taken as the one it ran in"
    if _turn.session_ended(session) is False:
        return f"a process of its session {session['value']} still runs"
    return None


def resume_script(entry: dict) -> str:
    _, P, _ = I.herdr_modules()
    import _start as S
    launch = Path(entry["launch_script"])
    text = launch.read_text(encoding="utf-8")
    words = shlex.split(text.partition("\n")[2])
    if len(words) < 3 or words[0] != "exec" or words[-1] != entry["launch_line"]:
        raise I.Refused(f"{launch} does not hold the launch command with its prompt")
    script = launch.with_name(f"resume-{entry['attempt_id']}.sh")
    script.unlink(missing_ok=True)
    if entry.get("kind") == "codex":
        S.write_script(str(script), codex_resume_argv(entry, words[1:-1]))
    else:
        S.write_script(str(script), [*words[1:-1], "--resume", P.entry_session(entry)["value"]])
    if entry.get("cwd"):
        first, _, command = script.read_text(encoding="utf-8").partition("\n")
        script.write_text(f"{first}\ncd {shlex.quote(entry['cwd'])} || exit 1\n{command}", encoding="utf-8")
    return str(script)


def without_state(words: list[str]) -> list[str]:
    kept, skip = [], False
    for index, word in enumerate(words):
        if skip:
            skip = False
        elif word == "-c" and index + 1 < len(words) and words[index + 1].startswith("hooks.state="):
            skip = True
        else:
            kept.append(word)
    return kept


def codex_resume_argv(entry: dict, words: list[str]) -> list[str]:
    import providers
    if not words or words[0] != "codex":
        raise I.Refused(f"the launch script's command is {words[:1]}, not codex")
    if not entry.get("cwd"):
        raise I.Refused("its ledger entry records no directory to resume in")
    arguments = without_state(words[1:])
    try:
        guarded = providers.resumed_codex_args(arguments, entry["cwd"])
    except providers.ChoiceRefused as error:
        raise I.Refused(str(error)) from error
    return ["codex", "resume", *guarded, "-C", entry["cwd"], entry["codex_thread"]]


def confirm(entry: dict) -> str | None:
    C, P, _ = I.herdr_modules()
    import _start as S
    pane, session = entry["pane_id"], P.entry_session(entry)
    if entry.get("kind") == "codex":
        return confirm_codex(entry, session)
    end = time.monotonic() + S.LAUNCH_OBSERVE_S
    while True:
        observed = C.run_herdr(["agent", "get", pane], HERDR_TIMEOUT_S)
        agent = ((observed.get("json") or {}).get("result") or {}).get("agent") or {}
        named = P.session_identity(agent) == session
        status = agent.get("agent_status")
        held = named and status in S.RECOGNISED and P.binding(entry, agent) is True
        if held:
            return None
        if time.monotonic() >= end:
            if not named:
                why = f"herdr did not name session {session['value']} for the pane"
            elif status not in S.RECOGNISED:
                why = f"herdr shows the agent {status}"
            else:
                why = "the Supervisor's registry and the process's file did not show the session in the pane"
            return (f"the resume line was run in pane {pane}, but within {S.LAUNCH_OBSERVE_S:g} s {why}, "
                    "so no message was sent")
        C.sleep(S.LAUNCH_POLL_S)


def confirm_codex(entry: dict, session: dict) -> str | None:
    C, P, _ = I.herdr_modules()
    import _start as S
    pane = entry["pane_id"]
    end = time.monotonic() + S.LAUNCH_OBSERVE_S
    while True:
        observed = C.run_herdr(["agent", "get", pane], HERDR_TIMEOUT_S)
        agent = ((observed.get("json") or {}).get("result") or {}).get("agent") or {}
        status = agent.get("agent_status")
        bound = P.registry_binds(session, pane)
        if bound and agent.get("agent") == "codex" and status in S.RECOGNISED:
            return None
        if time.monotonic() >= end:
            if not bound:
                why = f"the Supervisor's registry did not bind codex:{session['value']} to a process in the pane"
            elif agent.get("agent") != "codex":
                why = f"herdr shows the pane's agent as {agent.get('agent')}, not codex"
            else:
                why = f"herdr shows the agent {status}"
            return (f"the resume line was run in pane {pane}, but within {S.LAUNCH_OBSERVE_S:g} s {why}, "
                    "so no message was sent")
        C.sleep(S.LAUNCH_POLL_S)


def bring_back(root: Path, name: str, entry: dict) -> str | None:
    I.herdr_modules()
    import _start as S
    import _turn
    pane = entry["pane_id"]
    with _turn.sending(root, name):
        idle, info = S.shell_idle(pane, entry["kind"])
        if not idle:
            busy = [p.get("argv0") or p.get("name") for p in info.get("foreground_processes") or []]
            return f"the shell of pane {pane} is not idle (foreground {busy}), so nothing was run"
        script = resume_script(entry)
        try:
            with work_marks.launching(work_marks.investigation_work(root, name)):
                call = S.submit(pane, script)
        except work_marks.Ending as exc:
            return f"{exc}, so nothing was run"
        if call["exit"] != 0:
            return f"herdr did not run the resume line in pane {pane}: {call['json']}"
        return confirm(entry)


def resume_one(root: Path, name: str, named: bool) -> tuple[str, str, bool]:
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        return REFUSED, f"there is no investigation {name} in this repository", True
    status = I.read_json(directory / "status.json")
    if reason := over_reason(root, name, status):
        return REFUSED, reason, True
    herdr = status.get("herdr") or {}
    absent = REFUSED if named else PASSED_OVER
    if herdr.get("host_agent"):
        return absent, "its agent runs in the Supervisor's agent host, not in a herdr pane", named
    entry = ledger_entry(herdr)
    if entry is None:
        return absent, "its ledger records no agent", named
    if reason := unavailable(entry):
        return absent, reason, named
    if reason := lacking(entry) or bring_back(root, name, entry):
        return REFUSED, reason, True
    try:
        import board_service
        board_service.system_text(root, name, kind="resume", body=MESSAGE)
    except Exception as exc:
        return BROUGHT_BACK, f"the message did not reach it: {exc}", True
    return BROUGHT_BACK, "", False


def listed_investigations():
    seen = set()
    for line in investigation_links.served_lines():
        root = Path(os.path.expanduser(line)).resolve()
        if root in seen:
            continue
        seen.add(root)
        for found in sorted((root / "_dev/explore").glob("*/status.json")):
            yield root, found.parent.name


def run(args, root: Path) -> int:
    names = list(dict.fromkeys(args.name or []))
    targets = ((root, name) for name in names) if names else listed_investigations()
    failed, printed = False, 0
    for repository, name in targets:
        try:
            if not names:
                status = I.read_json(I.run_path(repository, name) / "status.json")
                if over_reason(repository, name, status):
                    continue
            outcome, reason, bad = resume_one(repository, name, bool(names))
        except Exception as exc:
            outcome, reason, bad = REFUSED, str(exc) or type(exc).__name__, True
        reason = " ".join(reason.split())
        print(f"{repository} {name}: {outcome}" + (f": {reason}" if reason else ""), flush=True)
        failed, printed = failed or bad, printed + 1
    if not printed:
        print("No investigation that is not over is listed, so none was brought back.")
    return int(failed)
