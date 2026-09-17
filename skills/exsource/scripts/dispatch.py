#!/usr/bin/env python3
"""Dispatch one exsource worker (grok, local shelf search, or codex fallback)."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "reference" / "sources.json"
CONTRACT_PATH = ROOT / "reference" / "output-contract.json"
SHELF_PY = Path(__file__).resolve().parent / "shelf.py"
MODEL = "grok-4.6"
EFFORT = "high"
CODEX_MODEL = "gpt-5.6-sol"
CODEX_EFFORT = "high"
DEFAULT_TIMEOUT = 1800
# Wave workers are bounded below this by run.py (WAVE_TIMEOUT). Keep the CLI
# default at 1800 so a direct dispatch.py call still matches SKILL.md.
AUTH_SKIP_NEEDLES = (
    "auth",
    "gh_token",
    "github_token",
    "unauthorized",
    "401",
    "sign-in",
    "logged out",
    "exit 4",
    "gh search code",
)
SCRATCH_ROOT = Path.home() / ".local" / "state" / "exsource" / "scratch"
CHATGPT_ASK = Path.home() / ".claude" / "skills" / "chatgpt-app" / "scripts" / "ask.py"
CHATGPT_LOCK = Path.home() / ".local" / "state" / "exsource" / "chatgpt.lock"
REQUIRED_KEYS = (
    "source",
    "docs",
    "tools_count",
    "tools_list",
)
NULLABLE_KEYS = frozenset()
# Optional payload keys and the default written when a worker omits them
# (d-ah-20260916-005): the owner ruled that the payload carries only what the
# intent judgement needs, so title, class, fetched, lang, api, question, sent,
# rejected and skip-reason are no longer demanded of every worker.
OPTIONAL_DEFAULTS = {
    "question": "",
    "sent": [],
    "rejected": [],
    "skip-reason": None,
}
DOC_KEYS = (
    "url",
    "grade",
    "why",
    "master",
    "terminal-url",
    "needs-chase",
    "published",
    "updated",
)
DOC_OPTIONAL_DEFAULTS = {"api": None}
STRIP_ENV = {
    f"GROK_{vendor}_{cell}_ENABLED": "false"
    for vendor in ("CLAUDE", "CURSOR")
    for cell in ("SKILLS", "RULES", "AGENTS", "MCPS", "HOOKS")
}
# Auto-compact at 35% of grok's 500K window (175K), under the 200K billing
# cliff. Measured on r-20260915-selftracking-ingest wave 01: the web-bind
# workers averaged 190K-500K input per model call with the 80% default and
# never compacted. The knob is measured in the grok manual §5.6.
COMPACT_ENV = {"GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"}
BIND_TOOLS = {
    "web": "web_search,web_fetch,read_file,grep,list_dir",
    "shell": "read_file,grep,list_dir,run_terminal_cmd",
    "x": "x_search",
    "mixed": "web_search,web_fetch,read_file,grep,list_dir,run_terminal_cmd",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_sources() -> list[dict[str, Any]]:
    data = load_json(SOURCES_PATH)
    if not isinstance(data, list):
        raise RuntimeError("sources.json is not an array")
    return data


def find_source(source_id: str) -> dict[str, Any] | None:
    for row in load_sources():
        if row.get("id") == source_id:
            return row
    return None


HOME_STR = str(Path.home())


def tildify_text(text: str) -> str:
    """Rewrite absolute paths under the home directory to the `~` form.

    The shelf repo's leak-check hook rejects absolute home paths (HOMEPATH),
    so every record this skill writes into a shelf must carry `~/...` and
    expand on use. Concurrent sessions commit their own run dirs; a record
    that cannot be committed is a hole for whoever wrote it.
    """
    return text.replace(HOME_STR + "/", "~/").replace(HOME_STR, "~")


def tildify(data: Any) -> Any:
    if isinstance(data, str):
        return tildify_text(data)
    if isinstance(data, list):
        return [tildify(x) for x in data]
    if isinstance(data, dict):
        return {k: tildify(v) for k, v in data.items()}
    return data


def write_json(path: Path, data: Any) -> None:
    text = json.dumps(tildify(data), ensure_ascii=False, indent=2) + "\n"
    if str(path) == "/dev/null":
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def utc_stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")


def iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def grok_bin() -> str | None:
    found = shutil.which("grok")
    if found:
        return found
    fallback = Path.home() / ".grok" / "bin" / "grok"
    if fallback.is_file():
        return str(fallback)
    return None


def codex_bin() -> str | None:
    return shutil.which("codex")


def isolated_home(tmp: Path, real_home: Path | None = None) -> Path:
    src = (real_home or Path.home()) / ".grok"
    dest = tmp / "home"
    dest.mkdir()
    if src.exists():
        (dest / ".grok").symlink_to(src)
    return dest


def gh_token() -> str | None:
    """Return the gh CLI's stored token, or None when gh is absent or logged out.

    The worker runs under an isolated HOME, so gh cannot reach the keyring or
    ~/.config/gh there; the token has to travel as GH_TOKEN. Never log it.
    """
    gh = shutil.which("gh")
    if not gh:
        return None
    try:
        out = subprocess.run(
            [gh, "auth", "token"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    tok = out.stdout.strip()
    return tok if out.returncode == 0 and tok else None


def worker_env() -> dict[str, str]:
    """Worker environment: the caller's env (API keys live in the global shell
    env by the owner's ruling) plus the GROK strip flags, plus GH_TOKEN pulled
    from the gh keyring when the caller did not set one."""
    env = os.environ.copy()
    env.update(STRIP_ENV)
    env.update(COMPACT_ENV)
    if not env.get("GH_TOKEN") and not env.get("GITHUB_TOKEN"):
        tok = gh_token()
        if tok:
            env["GH_TOKEN"] = tok
    return env


def strip_env_csv() -> str:
    shown = {**STRIP_ENV, **COMPACT_ENV}
    return ",".join(f"{k}={shown[k]}" for k in sorted(shown))


def last_balanced_object(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    decoder = json.JSONDecoder()
    last = None
    index = 0
    while index < len(text):
        if text[index] != "{":
            index += 1
            continue
        try:
            candidate, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(candidate, dict):
            last = candidate
        index += end
    return last


def repair_reply_text(text: str) -> str:
    """Undo what the ChatGPT app's innerText does to a JSON reply: a bare URL
    is rendered as a link and comes back as `"url": "\nhttps://…\n"`, and a
    citation chip lands inside a string as `\nReddit\n`. Inside every JSON
    string literal, runs of control characters become one space, and a string
    that then starts with a URL is trimmed. Text outside strings is untouched.
    """
    out: list[str] = []
    in_str = False
    escaped = False
    buf: list[str] = []
    for ch in text or "":
        if in_str:
            if escaped:
                buf.append(ch)
                escaped = False
            elif ch == "\\":
                buf.append(ch)
                escaped = True
            elif ch == '"':
                value = "".join(buf)
                value = re.sub(r"[ \t]*[\x00-\x1f]+[ \t]*", " ", value)
                stripped = value.strip()
                if stripped.startswith(("http://", "https://")):
                    value = stripped.split(" ")[0] if " " in stripped else stripped
                out.append(value)
                out.append('"')
                in_str = False
                buf = []
            else:
                buf.append(ch)
        else:
            out.append(ch)
            if ch == '"':
                in_str = True
                buf = []
    if in_str:
        out.append("".join(buf))
    return "".join(out)


def parse_envelope(stdout: str) -> dict[str, Any] | None:
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        return parsed
    return None


def extract_payload(stdout: str) -> dict[str, Any] | None:
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        structured = parsed.get("structuredOutput")
        if isinstance(structured, dict):
            return structured
        if "structuredOutput" not in parsed and "stopReason" not in parsed:
            return parsed
        raw_text = parsed.get("text")
        if isinstance(raw_text, str):
            try:
                inner = json.loads(raw_text)
            except json.JSONDecodeError:
                inner = last_balanced_object(raw_text)
            if isinstance(inner, dict):
                return inner
        return None
    last = last_balanced_object(text)
    if last is None:
        return None
    structured = last.get("structuredOutput")
    if isinstance(structured, dict):
        return structured
    if "structuredOutput" not in last and "stopReason" not in last:
        return last
    return None


def extract_codex_payload(stdout: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    session_id = None
    last_text = None
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "thread.started":
            session_id = event.get("thread_id")
        if event.get("type") == "item.completed":
            item = event.get("item") or {}
            if isinstance(item, dict) and item.get("type") == "agent_message":
                last_text = item.get("text")
        if event.get("type") == "agent_message":
            last_text = event.get("text") or event.get("message")
    payload = None
    if isinstance(last_text, str):
        try:
            parsed = json.loads(last_text)
        except json.JSONDecodeError:
            parsed = last_balanced_object(last_text)
        if isinstance(parsed, dict):
            payload = parsed
    envelope = {
        "stopReason": None,
        "num_turns": None,
        "total_cost_usd": None,
        "sessionId": session_id,
    }
    return payload, envelope


def missing_required(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["(payload is not an object)"]
    missing = []
    for name in REQUIRED_KEYS:
        if name not in payload:
            missing.append(name)
        elif name not in NULLABLE_KEYS and payload[name] is None:
            missing.append(name)
    docs = payload.get("docs")
    if isinstance(docs, list):
        for i, doc in enumerate(docs):
            if not isinstance(doc, dict):
                missing.append(f"docs[{i}]")
                continue
            for key in DOC_KEYS:
                if key not in doc:
                    missing.append(f"docs[].{key}")
                    break
    return missing


def envelope_error(envelope: dict[str, Any] | None) -> str | None:
    if not isinstance(envelope, dict):
        return None
    err = envelope.get("error")
    if isinstance(err, str) and err.strip():
        return err
    if err not in (None, "", False):
        return repr(err)
    return None


def auth_hole_from_payload(payload: dict[str, Any] | None) -> str | None:
    """Whole-source auth failure is a hole, not an empty successful sweep.

    Empty docs is a real answer only when skip-reason is null. A skip-reason
    that names auth / GH_TOKEN / 401 / gh exit 4 means the source was not
    searched; callers must not read 0 docs as "the source had nothing".
    """
    if not isinstance(payload, dict):
        return None
    docs = payload.get("docs")
    if isinstance(docs, list) and len(docs) > 0:
        return None
    sr = payload.get("skip-reason")
    if not isinstance(sr, str) or not sr.strip():
        return None
    blob = sr.lower()
    if any(n in blob for n in AUTH_SKIP_NEEDLES):
        return f"auth: {sr.strip()[:180]}"
    return None


def apply_auth_hole(rec: dict[str, Any]) -> dict[str, Any]:
    if rec.get("ok") is not True:
        return rec
    payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else None
    hole = auth_hole_from_payload(payload)
    if not hole:
        return rec
    out = dict(rec)
    out["ok"] = False
    out["hole"] = hole
    return out


def hole_from_exit(exit_code: int | None, stderr: str) -> str:
    text = (stderr or "")[:200]
    if text.strip():
        return text
    if isinstance(exit_code, int) and exit_code < 0:
        return f"signal {abs(exit_code)}"
    return f"exit {exit_code}"


def envelope_slice(envelope: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(envelope, dict):
        return None
    return {
        "stopReason": envelope.get("stopReason"),
        "num_turns": envelope.get("num_turns"),
        "total_cost_usd": envelope.get("total_cost_usd"),
        "sessionId": envelope.get("sessionId"),
    }


def effective_bind(row: dict[str, Any]) -> str | None:
    send = row.get("send-shape") or {}
    if isinstance(send, dict) and send.get("bind") is not None:
        return send.get("bind")
    return row.get("bind")


def expected_canary(row: dict[str, Any]) -> int | None:
    send = row.get("send-shape") or {}
    if isinstance(send, dict) and send.get("bind") is not None:
        value = send.get("canary")
    else:
        value = row.get("canary")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def resolve_cwd(row: dict[str, Any], args: argparse.Namespace, source_id: str) -> str:
    send = row.get("send-shape") or {}
    cwd = None
    if isinstance(send, dict) and send.get("cwd"):
        cwd = send.get("cwd")
    elif args.cwd:
        cwd = args.cwd
    if cwd is None:
        cwd = str(SCRATCH_ROOT / f"{source_id}-{utc_stamp()}")
    if "<shelf>" in str(cwd):
        if not args.shelf:
            raise ValueError("SHELF-REQUIRED")
        cwd = str(cwd).replace("<shelf>", args.shelf)
    return str(Path(os.path.expanduser(cwd)))


def needs_shelf(row: dict[str, Any], args: argparse.Namespace) -> bool:
    if effective_bind(row) == "local":
        return True
    send = row.get("send-shape") or {}
    cwd = None
    if isinstance(send, dict) and send.get("cwd"):
        cwd = send.get("cwd")
    elif args.cwd:
        cwd = args.cwd
    return cwd is not None and "<shelf>" in str(cwd)


def grok_argv(
    bin_path: str,
    prompt: str,
    bind: str,
    deny: list[str],
    cwd: str,
) -> list[str]:
    tools = BIND_TOOLS[bind]
    cmd = [
        bin_path,
        "-p",
        prompt,
        "-m",
        MODEL,
        "--effort",
        EFFORT,
        "--output-format",
        "json",
        "--tools",
        tools,
        "--disallowed-tools",
        "Agent",
    ]
    for rule in deny:
        cmd.extend(["--deny", rule])
    cmd.extend(["--cwd", cwd])
    return cmd


def codex_argv(bin_path: str, prompt: str, cwd: str) -> list[str]:
    return [
        bin_path,
        "exec",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--json",
        "-m",
        CODEX_MODEL,
        "-c",
        f"model_reasoning_effort={CODEX_EFFORT}",
        "-C",
        cwd,
        prompt,
    ]


def chatgpt_argv(prompt: str, cwd: str, timeout: int) -> list[str]:
    """chatgpt-app ask.py: a new chat, the brief as the prompt, the picker's
    model recorded beside the dispatch. No tools, no deny list. Not
    --temporary: it goes through System Events, needs the Accessibility
    permission and the window frontmost, and exited 4 on the first live
    dispatch (r-20260915-smoke-chatgpt); seats rejected it for the same
    reason in d-ah-20260915-009. The chat stays in the owner's history."""
    return [
        sys.executable,
        str(CHATGPT_ASK),
        "--new",
        "--timeout",
        str(timeout),
        "--meta",
        str(Path(cwd) / "chatgpt-meta.json"),
        prompt,
    ]


def shelf_argv(
    shelf: str,
    question: str,
    classes: str,
    genre: str | None,
    out: Path,
) -> list[str]:
    cmd = [
        sys.executable,
        str(SHELF_PY),
        "search",
        "--shelf",
        shelf,
        "--question",
        question,
        "--classes",
        classes,
        "--out",
        str(out),
    ]
    if genre:
        cmd.extend(["--genre", genre])
    return cmd


def result_obj(
    source: str,
    runtime: str,
    argv: list[str],
    started: str,
    seconds: float | None,
    exit_code: int | None,
    ok: bool,
    hole: str | None,
    canary_filled: int | None,
    canary_degraded: int | None,
    payload: dict[str, Any] | None,
    envelope: dict[str, Any] | None,
) -> dict[str, Any]:
    if isinstance(payload, dict):
        for key, default in OPTIONAL_DEFAULTS.items():
            payload.setdefault(key, default)
        docs = payload.get("docs")
        if isinstance(docs, list):
            for doc in docs:
                if isinstance(doc, dict):
                    for key, default in DOC_OPTIONAL_DEFAULTS.items():
                        doc.setdefault(key, default)
    return {
        "source": source,
        "runtime": runtime,
        "argv": argv,
        "started": started,
        "seconds": seconds,
        "exit": exit_code,
        "ok": ok,
        "hole": hole,
        "canary-filled": canary_filled,
        "canary-degraded": canary_degraded,
        "payload": payload,
        "envelope": envelope,
    }


def run_subprocess(
    cmd: list[str],
    timeout: int,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> tuple[int, str, str, str | None]:
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            env=env,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except subprocess.TimeoutExpired as exc:
        child = getattr(exc, "process", None)
        pid = getattr(child, "pid", None)
        if isinstance(pid, int):
            try:
                os.killpg(pid, 9)
            except (ProcessLookupError, PermissionError, OSError):
                pass
        return -1, "", "", f"timeout {timeout}s"
    except FileNotFoundError:
        return -1, "", "", f"binary missing {cmd[0]}"
    return proc.returncode, proc.stdout or "", proc.stderr or "", None


def inspect_grok(scratch: str, inspect_out: Path, env: dict[str, str], fake: bool) -> None:
    if fake:
        write_json(inspect_out, {"fake": True})
        return
    bin_path = grok_bin() or "grok"
    code, stdout, stderr, err = run_subprocess(
        [bin_path, "inspect", "--json"],
        timeout=60,
        env=env,
        cwd=scratch,
    )
    if err:
        inspect_out.write_text(tildify_text(json.dumps({"error": err})) + "\n", encoding="utf-8")
        return
    if stdout.strip():
        inspect_out.write_text(tildify_text(stdout), encoding="utf-8")
    else:
        inspect_out.write_text(tildify_text(stderr), encoding="utf-8")
    _ = code


def canary_outcome(
    payload: dict[str, Any] | None,
    expected: int | None,
    runtime: str,
    fake: bool,
) -> tuple[str | None, int | None, int | None, bool]:
    """Return (hole, canary-filled, canary-degraded, keep_ok)."""
    if fake or runtime in ("local", "codex"):
        return None, None, None, True
    if not isinstance(payload, dict):
        return None, None, None, True
    count = payload.get("tools_count")
    if not isinstance(count, int) or isinstance(count, bool):
        return None, None, None, True
    if expected is None:
        return None, count, None, True
    if count in (22, 32) or count > expected:
        return f"canary {count} != expected {expected}", None, None, False
    if count < expected:
        return None, None, count, True
    return None, None, None, True


def dispatch(args: argparse.Namespace) -> int:
    show = os.environ.get("EXSOURCE_SHOW_DISPATCH") == "1"
    fake_dir = os.environ.get("EXSOURCE_FAKE_ENVELOPE")
    fake = bool(fake_dir)
    started = iso_now()
    source_id = args.source
    row = find_source(source_id)
    if row is None:
        print(f"SOURCE-UNKNOWN {source_id}", file=sys.stderr)
        return 2
    if row.get("status") == "stub":
        print("STUB", file=sys.stderr)
        return 3

    bind = effective_bind(row)
    substitute = args.substitute_runtime == "codex"
    if substitute and bind in ("web", "x", "mixed", "chatgpt"):
        print("NO-SUBSTITUTE-ROUTE", file=sys.stderr)
        out = result_obj(
            source_id, "codex", [], started, None, 4, False,
            "NO-SUBSTITUTE-ROUTE", None, None, None, None,
        )
        write_json(Path(args.out), out)
        return 4

    if needs_shelf(row, args) and not args.shelf:
        print("SHELF-REQUIRED", file=sys.stderr)
        return 2
    if bind == "local" and not args.classes:
        print("CLASSES-REQUIRED", file=sys.stderr)
        return 2
    if bind == "local" and not args.question:
        print("QUESTION-REQUIRED", file=sys.stderr)
        return 2

    cwd = resolve_cwd(row, args, source_id)
    brief_text = Path(args.brief).read_text(encoding="utf-8") if args.brief else ""
    deny = list(row.get("deny") or [])
    if bind == "local":
        runtime = "local"
    elif bind == "chatgpt":
        runtime = "chatgpt"
    elif substitute and bind == "shell":
        runtime = "codex"
    else:
        runtime = "grok"
    if bind == "local":
        argv = shelf_argv(
            args.shelf, args.question, args.classes, args.genre,
            Path(tempfile.gettempdir()) / f"exsource-shelf-{source_id}.json",
        )
    elif runtime == "codex":
        argv = codex_argv(codex_bin() or "codex", brief_text, cwd)
    elif runtime == "chatgpt":
        argv = chatgpt_argv(brief_text, cwd, args.timeout)
    else:
        argv = grok_argv(grok_bin() or "grok", brief_text, bind or "web", deny, cwd)

    if show:
        print(f"argv: {shlex.join(argv)}")
        print(f"env: {strip_env_csv()}")
        print(f"prompt-bytes: {len(brief_text.encode('utf-8'))}")
        return 0

    if not show:
        Path(cwd).mkdir(parents=True, exist_ok=True)

    env = worker_env()
    home_tmp = tempfile.TemporaryDirectory(prefix="exsource-home-")
    env["HOME"] = str(isolated_home(Path(home_tmp.name)))

    if args.inspect_out:
        inspect_grok(cwd, Path(args.inspect_out), env, fake)

    t0 = time.monotonic()
    hole = None
    payload = None
    envelope = None
    exit_code = None
    stdout = ""
    stderr = ""
    canary_filled = None
    canary_degraded = None
    ok = False

    try:
        if fake:
            fake_root = Path(fake_dir)
            fallback = fake_root / f"{source_id}.json"
            out_name = Path(args.out).name
            preferred = fake_root / out_name
            # Per-source shared chase writes --out web-chase.<source-id>.json;
            # prefer that file when present, else <source>.json.
            if (
                out_name
                and out_name not in {"null", "/dev/null"}
                and preferred != fallback
                and preferred.is_file()
            ):
                fake_path = preferred
            else:
                fake_path = fallback
            argv = ["fake", str(fake_path)]
            if not fake_path.is_file():
                hole = f"fake envelope missing {source_id}"
                exit_code = 0
            else:
                stdout = fake_path.read_text(encoding="utf-8")
                exit_code = 0
                envelope = parse_envelope(stdout)
                if envelope is None:
                    hole = "stdout is not JSON"
                else:
                    err = envelope_error(envelope)
                    if err:
                        hole = err
                    else:
                        payload = extract_payload(stdout)
                        if payload is None:
                            hole = "no balanced JSON object in text"
                        else:
                            missing = missing_required(payload)
                            if missing:
                                hole = f"missing required keys: {', '.join(missing)}"
                            else:
                                hole = auth_hole_from_payload(payload)
            seconds = time.monotonic() - t0
            ok = hole is None
            out = result_obj(
                source_id, runtime, argv, started, seconds, exit_code, ok,
                hole, None, None, payload, envelope_slice(envelope),
            )
            write_json(Path(args.out), out)
            return 0 if ok else 1

        if bind == "local":
            tmp_out = Path(cwd) / "shelf-search.json"
            argv = shelf_argv(
                args.shelf, args.question, args.classes, args.genre, tmp_out,
            )
            if not SHELF_PY.is_file():
                hole = "binary missing shelf.py"
                seconds = args.timeout
                out = result_obj(
                    source_id, runtime, argv, started, seconds, None, False,
                    hole, None, None, None, None,
                )
                write_json(Path(args.out), out)
                return 1
            exit_code, stdout, stderr, err = run_subprocess(argv, args.timeout, env=env)
            seconds = time.monotonic() - t0
            if err:
                hole = err
                if hole.startswith("timeout "):
                    seconds = args.timeout
            elif exit_code != 0:
                hole = hole_from_exit(exit_code, stderr)
            elif not tmp_out.is_file():
                hole = "shelf search wrote no output"
            else:
                try:
                    payload = load_json(tmp_out)
                except json.JSONDecodeError:
                    hole = "stdout is not JSON"
                if payload is not None:
                    missing = missing_required(payload)
                    if missing:
                        hole = f"missing required keys: {', '.join(missing)}"
            ok = hole is None
            out = result_obj(
                source_id, runtime, argv, started, seconds, exit_code, ok,
                hole, None, None, payload, None,
            )
            write_json(Path(args.out), out)
            return 0 if ok else 1

        if runtime == "chatgpt":
            if not CHATGPT_ASK.is_file():
                hole = "binary missing chatgpt-app ask.py"
                out = result_obj(
                    source_id, runtime, argv, started, time.monotonic() - t0,
                    None, False, hole, None, None, None, None,
                )
                write_json(Path(args.out), out)
                return 1
            # The app holds one conversation at a time; two live runs must
            # not interleave prompts. The caller's env is kept: ask.py drives
            # the app through CDP and System Events, not through grok.
            CHATGPT_LOCK.parent.mkdir(parents=True, exist_ok=True)
            with open(CHATGPT_LOCK, "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                exit_code, stdout, stderr, err = run_subprocess(
                    argv, args.timeout + 60, env=os.environ.copy(),
                )
            seconds = time.monotonic() - t0
            meta_path = Path(cwd) / "chatgpt-meta.json"
            envelope = None
            if meta_path.is_file():
                try:
                    envelope = load_json(meta_path)
                except json.JSONDecodeError:
                    envelope = None
            if err:
                hole = err
                if hole.startswith("timeout "):
                    seconds = args.timeout
            elif exit_code != 0:
                hole = f"chatgpt exit {exit_code}: " + hole_from_exit(exit_code, stderr)
            else:
                payload = last_balanced_object(stdout)
                if not isinstance(payload, dict) or missing_required(payload):
                    # innerText may have broken strings across lines; try the
                    # repaired text before calling it a hole.
                    repaired = last_balanced_object(repair_reply_text(stdout))
                    if isinstance(repaired, dict) and (
                        not isinstance(payload, dict)
                        or len(missing_required(repaired)) < len(missing_required(payload))
                    ):
                        payload = repaired
                if not isinstance(payload, dict):
                    hole = "no balanced JSON object in reply"
                    payload = None
                else:
                    payload.setdefault("tools_count", 0)
                    payload.setdefault("tools_list", [])
                    missing = missing_required(payload)
                    if missing:
                        hole = f"missing required keys: {', '.join(missing)}"
                    else:
                        hole = auth_hole_from_payload(payload)
            ok = hole is None
            out = result_obj(
                source_id, runtime, argv, started, seconds, exit_code, ok,
                hole, None, None, payload,
                {"runtime": "chatgpt", "meta": envelope} if isinstance(envelope, dict) else None,
            )
            write_json(Path(args.out), out)
            return 0 if ok else 1

        if runtime == "codex":
            bin_path = codex_bin()
            if not bin_path:
                hole = "binary missing codex"
                out = result_obj(
                    source_id, runtime, argv, started, time.monotonic() - t0,
                    None, False, hole, None, None, None, None,
                )
                write_json(Path(args.out), out)
                return 1
            argv = codex_argv(bin_path, brief_text, cwd)
            exit_code, stdout, stderr, err = run_subprocess(argv, args.timeout, env=env)
            seconds = time.monotonic() - t0
            if err:
                hole = err
                if hole.startswith("timeout "):
                    seconds = args.timeout
            elif exit_code != 0:
                hole = hole_from_exit(exit_code, stderr)
            else:
                payload, envelope = extract_codex_payload(stdout)
                if payload is None:
                    hole = "no balanced JSON object in text"
                else:
                    missing = missing_required(payload)
                    if missing:
                        hole = f"missing required keys: {', '.join(missing)}"
            ok = hole is None
            out = result_obj(
                source_id, runtime, argv, started, seconds, exit_code, ok,
                hole, None, None, payload, envelope,
            )
            write_json(Path(args.out), out)
            return 0 if ok else 1

        bin_path = grok_bin()
        if not bin_path:
            hole = "binary missing grok"
            out = result_obj(
                source_id, runtime, argv, started, time.monotonic() - t0,
                None, False, hole, None, None, None, None,
            )
            write_json(Path(args.out), out)
            return 1
        argv = grok_argv(bin_path, brief_text, bind or "web", deny, cwd)
        exit_code, stdout, stderr, err = run_subprocess(argv, args.timeout, env=env)
        seconds = time.monotonic() - t0
        if err:
            hole = err
            if hole.startswith("timeout "):
                seconds = args.timeout
        elif exit_code != 0:
            hole = hole_from_exit(exit_code, stderr)
        else:
            envelope = parse_envelope(stdout)
            if envelope is None:
                hole = "stdout is not JSON"
            else:
                err_msg = envelope_error(envelope)
                if err_msg:
                    hole = err_msg
                else:
                    payload = extract_payload(stdout)
                    if payload is None:
                        hole = "no balanced JSON object in text"
                    else:
                        missing = missing_required(payload)
                        if missing:
                            hole = f"missing required keys: {', '.join(missing)}"
                        else:
                            c_hole, canary_filled, canary_degraded, keep_ok = canary_outcome(
                                payload, expected_canary(row), runtime, fake=False,
                            )
                            if c_hole:
                                hole = c_hole
                            elif not keep_ok:
                                hole = c_hole
                            if hole is None:
                                hole = auth_hole_from_payload(payload)
        ok = hole is None
        # canary mismatch keeps payload
        out = result_obj(
            source_id, runtime, argv, started, seconds, exit_code, ok,
            hole, canary_filled, canary_degraded, payload, envelope_slice(envelope),
        )
        write_json(Path(args.out), out)
        return 0 if ok else 1
    finally:
        home_tmp.cleanup()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dispatch.py")
    parser.add_argument("--source", required=True)
    parser.add_argument("--brief", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--shelf", default=None)
    parser.add_argument("--classes", default=None)
    parser.add_argument("--genre", default=None)
    parser.add_argument("--inspect-out", default=None)
    parser.add_argument("--substitute-runtime", default=None)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--question", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return dispatch(args)
    except ValueError as exc:
        if str(exc) == "SHELF-REQUIRED":
            print("SHELF-REQUIRED", file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
