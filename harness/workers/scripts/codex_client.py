#!/usr/bin/env python3
import copy
import fcntl
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

MODEL = "gpt-6.2-sol"
EFFORT = "medium"
TUI_EFFORT = "high"

COMPACT_PERCENT = 90

READ_ONLY = "read-only"
READ_ONLY_NETWORK = "read-only-network"
WEB_NO_SHELL = "web-no-shell"
READ_CWD_WEB = "read-cwd-web"
WORKSPACE_WRITE = "workspace-write"
BYPASS = "bypass"
ISOLATED = "isolated"
ACCESS = (READ_ONLY, READ_ONLY_NETWORK, WEB_NO_SHELL, READ_CWD_WEB, WORKSPACE_WRITE, BYPASS, ISOLATED)
READ_ONLY_NETWORK_ARGS = (
    "-c", 'default_permissions="codex_ops_read_only_network"',
    "-c", 'permissions={codex_ops_read_only_network={filesystem={":root"="read",'
          '":slash_tmp"="read",":tmpdir"="read"},network={enabled=true}}}',
    "-c", 'web_search="live"',
)
NO_SHELL_ARGS = ("--disable", "shell_tool")
NO_IMAGE_ARGS = ("--disable", "view_image")
READ_CWD_WEB_PROFILE = "codex_ops_read_cwd_web"
BYPASS_FLAG = "--dangerously-bypass-approvals-and-sandbox"
PROFILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MINIMAL_READ = ":minimal"

MEASURED_VERSION = "0.167.0"

UPDATE_ARGS = ("-c", "check_for_update_on_startup=false")
CASK = "codex"

DEPTH0_ARGS = ("-c", "agents.enabled=false",
               "--disable", "multi_agent_v2",
               "--disable", "multi_agent")

CHOICE_ARGS = ("-c", "features.fast_mode=false",
               "-c", "features.ultrafast_mode=false",
               "-c", "service_tier=default",
               "-c", "notice.hide_rate_limit_model_nudge=true")

TOOL_ARGS = ("--disable", "plugins", "--disable", "apps")
NODE_REPL_OFF = ("-c", "mcp_servers.node_repl.enabled=false")


def has_node_repl(home=None):
    try:
        with open(Path(home or codex_home()) / "config.toml", "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return False
    return isinstance((data.get("mcp_servers") or {}).get("node_repl"), dict)


def tool_args(home=None):
    return list(TOOL_ARGS) + (list(NODE_REPL_OFF) if has_node_repl(home) else [])

EVENT_THREAD = "thread.started"
EVENT_TURN_COMPLETED = "turn.completed"
EVENT_TURN_FAILED = "turn.failed"
EVENT_ERROR = "error"

STDIN_NOTICE = "Reading additional input from stdin"
TIMEOUT = 1800

NEXT = {
    "update": "brew could not upgrade codex; the message carries its output. "
              "The installed build is unchanged",
    "binary": "install codex or pass the path of a working codex binary as bin",
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "schema": "express that part of the schema without the named keyword "
              "(anyOf, or a flatter object); Structured Outputs refuses it",
    "schema-refused": "the API refused a schema strict_schema() passed: add the "
                      "construct to UNSUPPORTED in codex_client.py and remeasure",
    "auth": "ask the owner to run `codex login` once; nothing here signs in",
    "usage-limit": "the owner's plan allowance is spent; wait for the time the "
                   "message names. Do not switch to an API key",
    "timeout": "rerun with a longer timeout",
    "turn-failed": "the model's turn failed with the message shown; rerun once, "
                   "and report it if it repeats",
    "exit": "codex exited before a turn completed; the stderr tail says why",
    "protocol": "keep stdout and stderr; the stream is not what the manual "
                "records for the build it was measured on, so run "
                "scripts/remeasure.py --live against the build the ERROR line names",
    "payload": "the turn completed but wrote no usable answer file; keep "
               "stdout and run scripts/remeasure.py --live",
    "thread": "more than one rollout holds that first prompt; make the prompt "
              "unique (a per-attempt path) before naming its thread",
}


class CodexOpsError(RuntimeError):

    def __init__(self, kind, message, run=None):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message
        self.next = NEXT[kind]
        self.run = run

    def report(self):
        return f"ERROR: {self}\nNEXT: {self.next}"


@dataclass
class Run:
    code: int = 0
    stdout: str = ""
    stderr: str = ""
    thread_id: str | None = None
    usage: list = field(default_factory=list)
    payload: object = None


def codex_home():
    env = os.environ.get("CODEX_HOME")
    return Path(env) if env else Path.home() / ".codex"


def auth_env(env, home=None):
    out = dict(env)
    out["CODEX_HOME"] = str(home or codex_home())
    return out


def binary_prefixes(bin="codex"):
    path = shutil.which(bin)
    if not path:
        raise CodexOpsError("binary", f"{bin} is not on PATH")
    dirs = []
    for p in (Path(path).parent, Path(os.path.realpath(path)).parent):
        if p not in dirs:
            dirs.append(p)
    return dirs


def _toml_str(value):
    return json.dumps(str(value))


def isolated_profile(name, *, home, writable, readable=(), bin="codex"):
    if not PROFILE_NAME.match(name or ""):
        raise CodexOpsError("argument", f"profile name must match {PROFILE_NAME.pattern}, got {name!r}")
    writable = [Path(p) for p in writable]
    readable = [Path(p) for p in readable]
    if not writable and not readable:
        raise CodexOpsError("argument", "an isolated profile needs the cwd among its writable or readable paths")
    for p in writable + readable:
        if not p.is_absolute():
            raise CodexOpsError("argument", f"profile paths must be absolute, got {p}")
    home = Path(home)
    if not home.is_dir():
        raise CodexOpsError("argument", f"home must be an existing directory, got {home}")
    lines = [f"default_permissions = {_toml_str(name)}", "", f"[permissions.{name}.filesystem]",
             f'":root" = "deny"', f'":slash_tmp" = "deny"', f'"{MINIMAL_READ}" = "read"']
    grants = [(p, "read") for p in binary_prefixes(bin)] + [(p, "read") for p in readable] \
        + [(p, "write") for p in writable]
    for p, mode in grants:
        lines.append(f"{_toml_str(p)} = {_toml_str(mode)}")
    lines += ["", f"[permissions.{name}.network]", "enabled = false", ""]
    path = home / f"{name}.config.toml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


_VERSIONS = {}


def state_dir():
    env = os.environ.get("CODEX_OPS_STATE")
    return Path(env) if env else Path.home() / ".local" / "state" / "codex-ops"


def check_version(bin="codex", env=None, timeout=30):
    path = shutil.which(bin) or bin
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise CodexOpsError("binary", f"{bin}: {exc}") from exc
    if key not in _VERSIONS:
        _VERSIONS[key] = probe_version(path, env=env, timeout=timeout)
    return _VERSIONS[key]


def probe_version(path, env=None, timeout=30):
    bin = path
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True,
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CodexOpsError("binary", f"`{bin} --version` failed: {exc}") from exc
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout or "")
    if proc.returncode != 0 or not match:
        raise CodexOpsError("binary", f"`{bin} --version` exit {proc.returncode}: "
                            f"{(proc.stdout or proc.stderr or '').strip()[:200]}")
    return match.group(0)


def _command(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def brew_cask_binary(bin="codex"):
    path = shutil.which(bin)
    if not path:
        return None
    real = os.path.realpath(path)
    return real if f"/Caskroom/{CASK}/" in real else None


def update_codex(bin="codex", command=_command):
    if not brew_cask_binary(bin):
        return {"skipped": f"{bin} is not Homebrew's {CASK} cask"}
    brew = shutil.which("brew")
    if not brew:
        return {"skipped": "brew is not on PATH"}
    lock_path = state_dir() / "update.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        before = probe_version(shutil.which(bin))
        code, out, err = command([brew, "outdated", "--cask", "--json=v2", CASK])
        try:
            outdated = bool(json.loads(out).get("casks"))
        except ValueError:
            raise CodexOpsError("update", f"brew outdated printed no JSON: {(out + err).strip()[-300:]}")
        if code != 0 and not outdated:
            raise CodexOpsError("update", f"brew outdated --cask {CASK} exit {code}: {(out + err).strip()[-300:]}")
        upgraded = False
        if outdated:
            code, out, err = command([brew, "upgrade", "--cask", CASK])
            if code != 0:
                raise CodexOpsError("update", f"brew upgrade --cask {CASK} exit {code}: "
                                    f"{(out + err).strip()[-500:]}")
            upgraded = True
        after = probe_version(shutil.which(bin))
        return {"before": before, "after": after, "upgraded": upgraded}


def _pins(effort=EFFORT, model=MODEL):
    return ["-m", model, "-c", f"model_reasoning_effort={effort}",
            "-c", f"model_post_turn_compact_threshold_percent={COMPACT_PERCENT}"]


def _choice(choice):
    if not isinstance(choice, dict) or not choice.get("model") or not choice.get("effort"):
        raise CodexOpsError("argument", f"a role choice needs a model and an effort, got {choice!r}")
    return str(choice["model"]), str(choice["effort"])


def exec_argv(prompt, *, access, cwd, schema_path=None, last_message_path=None,
              resume=None, bin="codex", home=None, profile=None, prompt_stdin=False,
              load_user_config=True, choice=None):
    if access not in ACCESS:
        raise CodexOpsError("argument", f"access must be one of {ACCESS}, got {access!r}")
    if access == ISOLATED and not (profile and PROFILE_NAME.match(profile)):
        raise CodexOpsError("argument", "access=ISOLATED needs profile=<name written by isolated_profile()>")
    if access != ISOLATED and profile is not None:
        raise CodexOpsError("argument", f"profile goes with access=ISOLATED only, not {access!r}")
    if not prompt or not str(prompt).strip():
        raise CodexOpsError("argument", "the prompt is empty")
    if not cwd or not Path(cwd).is_dir():
        raise CodexOpsError("argument", f"cwd must be an existing directory, got {cwd!r}")
    cwd = Path(cwd).resolve()
    if resume is not None and not str(resume).strip():
        raise CodexOpsError("argument", "resume is an empty thread id")
    for name, p in (("schema_path", schema_path), ("last_message_path", last_message_path)):
        if p is not None and not Path(p).parent.is_dir():
            raise CodexOpsError("argument", f"{name}'s directory does not exist: {p}")
    check_version(bin)
    cmd = [bin, "exec"]
    if resume:
        cmd += ["resume", str(resume)]
    if access == BYPASS:
        cmd.append(BYPASS_FLAG)
    elif access in (READ_ONLY_NETWORK, WEB_NO_SHELL):
        cmd += list(READ_ONLY_NETWORK_ARGS)
        if access == WEB_NO_SHELL:
            cmd += list(NO_SHELL_ARGS)
    elif access == READ_CWD_WEB:
        cmd += ["-p", READ_CWD_WEB_PROFILE, "-c", 'web_search="live"', *NO_IMAGE_ARGS]
    elif access == ISOLATED:
        cmd += ["-p", profile]
    elif resume:
        cmd += ["-c", f"sandbox_mode={access}"]
    else:
        cmd += ["--sandbox", access]
    cmd += ["--skip-git-repo-check", "--json"]
    if schema_path:
        cmd += ["--output-schema", str(schema_path)]
    if last_message_path:
        cmd += ["-o", str(last_message_path)]
    if choice is not None:
        model, effort = _choice(choice)
        cmd += _pins(effort, model) + list(CHOICE_ARGS) + list(DEPTH0_ARGS)
    else:
        cmd += _pins() + list(DEPTH0_ARGS)
    if load_user_config and access != READ_CWD_WEB:
        cmd += tool_args(home)
    else:
        cmd += [*TOOL_ARGS, "--ignore-rules", "--disable", "hooks",
                "-c", "project_doc_max_bytes=0"]
        if access != READ_CWD_WEB:
            cmd += ["--ignore-user-config"]
    if not resume:
        cmd += ["-C", str(cwd)]
    cmd.append("-" if prompt_stdin else str(prompt))
    return cmd


def tui_args(bin="codex", choice=None):
    check_version(bin)
    if choice is not None:
        model, effort = _choice(choice)
        return (_pins(effort, model) + list(CHOICE_ARGS) + list(DEPTH0_ARGS) + list(UPDATE_ARGS)
                + [BYPASS_FLAG])
    return _pins(TUI_EFFORT) + list(DEPTH0_ARGS) + list(UPDATE_ARGS) + [BYPASS_FLAG]


HOOKS_LIST_TIMEOUT = 60


def hooks_list(args, cwd):
    check_version()
    argv = ["codex", *args, "app-server"]
    with tempfile.TemporaryFile() as stderr:
        try:
            proc = subprocess.Popen(argv, cwd=str(cwd), env=auth_env(os.environ), stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=stderr, text=True, errors="replace")
        except OSError as exc:
            raise CodexOpsError("binary", f"`codex app-server` could not start: {exc}") from exc
        expired = threading.Event()
        watchdog = threading.Timer(HOOKS_LIST_TIMEOUT, lambda: (expired.set(), proc.kill()))
        watchdog.start()

        def send(message):
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()

        def answer(number):
            for line in proc.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if isinstance(message, dict) and message.get("id") == number and "method" not in message:
                    if not isinstance(message.get("result"), dict):
                        raise CodexOpsError("protocol", f"app-server refused request {number}: "
                                            f"{json.dumps(message.get('error'))[:400]}")
                    return message["result"]
            if expired.is_set():
                raise CodexOpsError("timeout", f"app-server did not answer within {HOOKS_LIST_TIMEOUT} s")
            stderr.seek(0)
            raise CodexOpsError("exit", "app-server ended before it answered: "
                                + stderr.read().decode("utf-8", "replace").strip()[-400:])

        try:
            send({"id": 1, "method": "initialize",
                  "params": {"clientInfo": {"name": "codex-ops", "version": "1"}}})
            answer(1)
            send({"method": "initialized"})
            send({"id": 2, "method": "hooks/list", "params": {"cwds": [str(cwd)]}})
            data = answer(2).get("data")
        except OSError as exc:
            raise CodexOpsError("exit", f"app-server's pipe failed: {exc}") from exc
        finally:
            watchdog.cancel()
            try:
                proc.stdin.close()
                proc.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            proc.stdout.close()
    if not (isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict)
            and isinstance(data[0].get("hooks"), list)):
        raise CodexOpsError("protocol", f"hooks/list answered no entry for {cwd}: {json.dumps(data)[:400]}")
    return data[0]


ROLLOUT_HEAD_LINES = 40
QUEUE_TIMEOUT = 60
_ROLLOUT_ID = re.compile(
    r"rollout-.*-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$")


def find_thread(needle, *, since, home=None):
    if not needle:
        raise CodexOpsError("argument", "find_thread needs a non-empty needle")
    root = Path(home or codex_home()) / "sessions"
    found = []
    for path in root.glob("*/*/*/rollout-*.jsonl"):
        match = _ROLLOUT_ID.search(path.name)
        if not match:
            continue
        try:
            if path.stat().st_mtime < since:
                continue
            with path.open(encoding="utf-8", errors="replace") as handle:
                head = "".join(line for _, line in zip(range(ROLLOUT_HEAD_LINES), handle))
        except OSError:
            continue
        if needle in head or json.dumps(needle)[1:-1] in head:
            found.append(match.group(1))
    if len(found) > 1:
        raise CodexOpsError("thread", f"{len(found)} rollouts hold the same first prompt: {sorted(found)}")
    return found[0] if found else None


def queue_argv(thread, message, bin="codex"):
    if not thread:
        raise CodexOpsError("argument", "queue_argv needs a thread id")
    check_version(bin)
    return [bin, "queue", "--thread", thread, "--message", message]



def queue_argv_unchecked(thread, message, bin="codex"):
    if not thread:
        raise CodexOpsError("argument", "queue_argv_unchecked needs a thread id")
    return [bin, "queue", "--thread", thread, "--message", message]


def usage_argv_unchecked(bin="codex"):
    return [bin, "app-server"]

def _subprocess_runner(argv, *, cwd, env, timeout, input):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True,
                          input=input, timeout=timeout, check=False)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


def run_exec(prompt, *, access, cwd, schema=None, resume=None, timeout=TIMEOUT,
             bin="codex", env=None, runner=None, load_user_config=True,
             scratch_dir=None, choice=None):
    if access == ISOLATED:
        raise CodexOpsError("argument", "run_exec does not take access=ISOLATED; use exec_argv with a profile")
    if access == READ_CWD_WEB and resume is not None:
        raise CodexOpsError("argument", "access=READ_CWD_WEB starts a fresh thread only")
    runner = runner or _subprocess_runner
    with tempfile.TemporaryDirectory(prefix="codex-ops-", dir=scratch_dir) as tmp:
        root = Path(tmp)
        schema_path = None
        if schema is not None:
            schema_path = root / "schema.json"
            schema_path.write_text(json.dumps(strict_schema(schema)), encoding="utf-8")
        answer = root / "answer.out"
        run_env = auth_env(env or os.environ)
        if access == READ_CWD_WEB:
            owner_auth = Path(run_env["CODEX_HOME"]) / "auth.json"
            run_env = _prompt_environment(root, owner_auth, run_env)
            if cwd and Path(cwd).is_dir():
                isolated_profile(READ_CWD_WEB_PROFILE, home=run_env["CODEX_HOME"], writable=(),
                                 readable=[Path(cwd).resolve()], bin=bin)
        argv = exec_argv(prompt, access=access, cwd=cwd, schema_path=schema_path,
                         last_message_path=answer, resume=resume, bin=bin, prompt_stdin=True,
                         load_user_config=load_user_config, choice=choice)
        try:
            code, out, err = runner(argv, cwd=str(Path(cwd).resolve()), env=run_env,
                                    timeout=timeout, input=str(prompt).encode("utf-8"))
        except subprocess.TimeoutExpired as exc:
            raise CodexOpsError("timeout", f"no exit after {timeout}s") from exc
        finally:
            if access == READ_CWD_WEB:
                _keep_refreshed_login(Path(run_env["CODEX_HOME"]) / "auth.json", owner_auth)
        return _judged(code, out, err, answer, schema is not None, bin)


def _judged(code, out, err, answer, structured, bin):
    try:
        return outcome(code, out, err, answer, structured=structured)
    except CodexOpsError as exc:
        if exc.kind != "protocol":
            raise
        raise CodexOpsError("protocol", f"{exc.message} (codex {check_version(bin)}; "
                            f"the manual was measured on {MEASURED_VERSION})", exc.run) from exc



PROMPT_ONLY_ARGS = (*NO_SHELL_ARGS, "-c", 'web_search="disabled"', *NO_IMAGE_ARGS)
PROMPT_ONLY_PROFILE = "codex_ops_prompt_only"


def _prompt_environment(root, owner_auth, env):
    home, codex = root / "home", root / "codex-home"
    home.mkdir()
    codex.mkdir()
    (codex / "auth.json").symlink_to(owner_auth)
    return dict(env, HOME=str(home), CODEX_HOME=str(codex))


def prompt_only(prompt, schema=None, *, timeout=TIMEOUT, bin="codex", runner=None):
    return _prompt_call(prompt, schema, timeout=timeout, bin=bin, runner=runner)[0].payload


def prompt_chosen(prompt, *, model, effort):
    return _prompt_call(prompt, None, timeout=TIMEOUT, bin="codex", runner=None,
                        choice={"model": model, "effort": effort})


def _rollout_lines(codex_home_dir):
    lines = []
    for path in sorted(Path(codex_home_dir, "sessions").glob("*/*/*/rollout-*.jsonl")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                lines.append(value)
    return lines


def _prompt_call(prompt, schema, *, timeout, bin, runner, choice=None):
    runner = runner or _subprocess_runner
    owner_auth = codex_home() / "auth.json"
    root = Path(tempfile.mkdtemp(prefix="codex-ops-prompt-"))
    try:
        env = _prompt_environment(root, owner_auth, os.environ)
        chome, work = Path(env["CODEX_HOME"]), root / "work"
        work.mkdir()
        isolated_profile(PROMPT_ONLY_PROFILE, home=chome, writable=[work.resolve()], bin=bin)
        schema_path = None
        if schema is not None:
            schema_path = root / "schema.json"
            schema_path.write_text(json.dumps(strict_schema(schema)), encoding="utf-8")
        answer = root / "answer.out"
        argv = exec_argv(prompt, access=ISOLATED, cwd=work, schema_path=schema_path,
                         last_message_path=answer, bin=bin, home=chome,
                         profile=PROMPT_ONLY_PROFILE, prompt_stdin=True, choice=choice)
        argv[-1:-1] = list(PROMPT_ONLY_ARGS)
        try:
            code, out, err = runner(argv, cwd=str(work.resolve()), env=env, timeout=timeout,
                                    input=str(prompt).encode("utf-8"))
        except subprocess.TimeoutExpired as exc:
            raise CodexOpsError("timeout", f"no exit after {timeout}s") from exc
        run = _judged(code, out, err, answer, schema is not None, bin)
        return run, _rollout_lines(chome)
    finally:
        _keep_refreshed_login(root / "codex-home" / "auth.json", owner_auth)
        shutil.rmtree(root, ignore_errors=True)


def _keep_refreshed_login(call_auth, owner_auth):
    if call_auth.is_symlink() or not call_auth.is_file():
        return
    target = Path(os.path.realpath(owner_auth))
    tmp = target.with_name(f".{target.name}.codex-ops-{os.getpid()}")
    shutil.copyfile(call_auth, tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)



def iter_events(stdout):
    for line in (stdout or "").split("\n"):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def _strict_events(stdout):
    events = []
    for line in (stdout or "").split("\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            return None
        if isinstance(event, dict):
            events.append(event)
    return events


def _error_text(err):
    if isinstance(err, dict):
        err = err.get("message") or json.dumps(err)
    if isinstance(err, str):
        try:
            inner = json.loads(err)
        except ValueError:
            inner = None
        if isinstance(inner, dict):
            nested = inner.get("error", inner)
            err = (nested.get("message") if isinstance(nested, dict) else None) or err
    return str(err) if err else ""


def outcome(code, stdout, stderr, last_message_path=None, *, structured=True):
    run = Run(code=code, stdout=stdout or "", stderr=stderr or "")
    events = _strict_events(run.stdout)
    if events is None:
        raise CodexOpsError("protocol", "a stdout line is not JSON", run)
    failure, pending, completed = "", "", False
    reports = {}
    for event in events:
        kind = event.get("type")
        if kind == EVENT_THREAD and isinstance(event.get("thread_id"), str):
            run.thread_id = event["thread_id"]
        elif kind == EVENT_TURN_FAILED:
            failure = _error_text(event.get("error")) or kind
            reports["failure"] = json.dumps(event)
        elif kind == EVENT_ERROR:
            pending = _error_text(event.get("message") or event.get("error")) or kind
            reports["pending"] = json.dumps(event)
        elif kind == EVENT_TURN_COMPLETED:
            pending, completed = "", True
            reports.pop("pending", None)
            if isinstance(event.get("usage"), dict):
                run.usage.append(event["usage"])
    err_tail = " | ".join([l for l in run.stderr.splitlines()
                           if l.strip() and STDIN_NOTICE not in l][-3:])[:400]
    text = failure or pending or (err_tail if code else "")
    seen = "\n".join([*reports.values(), run.stderr])
    if "hit your usage limit" in seen:
        raise CodexOpsError("usage-limit", text or "plan allowance spent", run)
    if "Not logged in" in seen or "401 Unauthorized" in seen:
        raise CodexOpsError("auth", "codex is not signed in", run)
    if "invalid_json_schema" in seen:
        raise CodexOpsError("schema-refused", text[:400], run)
    if failure or pending:
        raise CodexOpsError("turn-failed", text[:400], run)
    if code != 0:
        raise CodexOpsError("exit", f"exit {code}: {text}", run)
    if not completed:
        raise CodexOpsError("protocol", "exit 0 without turn.completed", run)
    if last_message_path is not None:
        try:
            raw = Path(last_message_path).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise CodexOpsError("payload", f"no answer file: {exc}", run) from exc
        if not raw:
            raise CodexOpsError("payload", "the answer file is empty", run)
        if structured:
            try:
                run.payload = json.loads(raw)
            except ValueError as exc:
                raise CodexOpsError("payload", f"answer is not JSON: {raw[:200]}", run) from exc
        else:
            run.payload = raw
    return run



UNSUPPORTED = ("allOf", "not", "if", "then", "else", "dependentRequired",
               "dependentSchemas", "patternProperties")


def strict_schema(schema):
    node = copy.deepcopy(schema)

    def harden(obj, path):
        if isinstance(obj, list):
            for i, sub in enumerate(obj):
                harden(sub, f"{path}[{i}]")
            return
        if not isinstance(obj, dict):
            return
        for key in UNSUPPORTED:
            if key in obj:
                raise CodexOpsError("schema", f"unsupported `{key}` at {path}")
        props = obj.get("properties")
        if isinstance(props, dict):
            had = set(obj.get("required") or ())
            for name in list(props):
                harden(props[name], f"{path}.properties.{name}")
                if name not in had:
                    props[name] = _nullable(props[name])
            obj["additionalProperties"] = False
            obj["required"] = list(props)
        for key in ("items", "prefixItems", "anyOf", "oneOf"):
            if key in obj:
                harden(obj[key], f"{path}.{key}")
        for key in ("$defs", "definitions"):
            for name, sub in (obj.get(key) or {}).items():
                harden(sub, f"{path}.{key}.{name}")

    harden(node, "$")
    return node


def _nullable(schema):
    if not isinstance(schema, dict) or not schema:
        return schema
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list):
            if not any(isinstance(s, dict) and s.get("type") == "null" for s in schema[key]):
                schema[key] = schema[key] + [{"type": "null"}]
            return schema
    kind = schema.get("type")
    if isinstance(kind, (str, list)) and "$ref" not in schema:
        kinds = [kind] if isinstance(kind, str) else list(kind)
        if "null" not in kinds:
            schema["type"] = kinds + ["null"]
        if isinstance(schema.get("enum"), list) and None not in schema["enum"]:
            schema["enum"] = schema["enum"] + [None]
        return schema
    return {"anyOf": [schema, {"type": "null"}]}
