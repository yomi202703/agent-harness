#!/usr/bin/env python3
"""The one place a caller in another skill learns how to call opencode.

A caller chooses only what the run means: the prompt, the working directory,
the agent, a model other than the pin, and permission rules. The rest is
decided here and cannot be overridden from a call: the model pin, a private
server (`--standalone`), `--format json`, the argv, how the stream is read and
what counts as a failure. No build is refused for its version; the manual
records the build its facts were measured on, and a run whose result is not
that shape is a `protocol` failure naming the build.

    prompt_only()                 a prompt-only call: the model reaches nothing
                                  outside the prompt; returns the answer
    run()                         run `opencode run` and return answer text, or raise
    run_command() + hole()        the same, for a caller that owns the process
    read_output()                 answer text out of a `--format json` stream
    check_version()               the version string of the binary, or raise

Every refusal and failure is an OpencodeOpsError whose report() is an ERROR
line and a NEXT line. Measured facts and their dates are in
../reference/opencode-manual.md.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Every dispatch pins the model. A bare `opencode run` without -m inherits
# the `model` key of the resolved config (openrouter/sakana/fugu-ultra on
# this machine), so the pin is the only receipt of the model a run used.
# opencode/glm-5.3-flash-free is in `opencode models` on 2.2.6 and answered
# with `subagent` denied (manual §3).
MODEL = "opencode/glm-5.3-flash-free"

# The models a prompt-only call may use, the first when the caller names none.
# Both answered under PROMPT_ONLY_RULES on 2026-11-11 (manual §8).
PROMPT_ONLY_MODELS = ("opencode/glm-5.3-flash-free", "opencode/deepseek-v4.1-flash-free")

# The build the manual's facts were measured on (manual §1). A record, not a
# gate: check_version() refuses no build for its version.
MEASURED_VERSION = "2.2.6"

BIN = "opencode"

TIMEOUT = 600

_VERSIONS = {}

# The environment variable that carries a run's configuration inline. On
# 2.2.6 `opencode debug config --standalone` lists its content as a
# configuration source (a document with no path), and its `permissions` rules
# land after the agent's built-in rules (manual §6).
CONFIG_ENV = "OPENCODE_CONFIG_CONTENT"
EFFECTS = ("allow", "deny", "ask")

# opencode starts every agent from `*`/`*` allow with `read` asks for *.env
# and *.env.* (permissions docs; `opencode debug agents`, manual §6). This
# rule goes before the caller's, so those asks become allows; the denies go
# after, unless the caller's rules name that action: `subagent` (the 2.x name
# of `task`) and `question`, which would wait on a person at the terminal.
BASE_RULE = {"action": "*", "resource": "*", "effect": "allow"}
DEFAULT_DENIES = ("subagent", "question")

# What a prompt-only call denies after BASE_RULE. The file tools stay listed,
# confined to the empty working directory by `external_directory`: the free
# tier refused calls with them denied (provider.free-limit, manual §7 and §8).
# `opencode_*` removes OpenCode's own tools, among them `opencode_session_move`,
# which moves the session to another directory; `opencode_worktree_remove`
# stays listed under it and removes only a worktree of the call's own project,
# which has none (measured 2026-11-11, manual §8).
PROMPT_ONLY_DENIES = ("external_directory", "shell", "webfetch", "websearch", "execute",
                      "subagent", "experimental_image_generate", "question", "opencode_*")

SCHEMA_INSTRUCTION = ("Answer with only one JSON object that follows this JSON Schema, "
                      "with nothing before or after it:")

# Exact unwrapped provider message measured on 2026-10-07, opencode 1.18.35
# (manual §9); not seen on 2.2.6. No spent-allowance message has been
# measured: `provider.free-limit` ("Free usage limit reached. ...") came from
# a call whose file tools were denied, not from a spent allowance (manual
# §7), so recognition stays disabled until a measured message is recorded.
ORIGIN_REFUSAL_MESSAGE = (
    "Error from provider (Console): OpenCode's free tier can only be used from within OpenCode"
)
QUOTA_MESSAGES = frozenset()

# What each failure kind means for the caller's next move.
NEXT = {
    "binary": "install opencode or pass the path of a working opencode binary as bin",
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "permission": "give every rule an allow or deny effect; nobody answers an ask "
                  "in an unattended run",
    "auth": "ask the owner to run `opencode auth login` once; nothing here signs in",
    "origin-refused": "the free tier refused this client origin, not the quota: "
                      "wait, retry once; if it repeats, fall back to a paid model. "
                      "Do not re-login; this is not an auth failure",
    "usage-limit": "the free-tier allowance is spent or throttled; wait and "
                   "retry once, or fall back to a paid model",
    "exit": "keep stdout and stderr and resolve the reported process/provider "
            "failure before deciding whether to retry",
    "protocol": "keep stdout and stderr; the stream is not what the manual "
                "records for the build it was measured on, so re-measure the "
                "manual against the build the ERROR line names",
    "payload": "the run completed but its answer is not what was asked; keep "
               "stdout, and rerun once or re-measure the manual",
    "timeout": "rerun with a longer timeout",
}


class OpencodeOpsError(RuntimeError):
    """A dispatch this module refused, or a run that failed.

    kind is a key of NEXT.
    """

    def __init__(self, kind, message):
        self.kind = kind
        self.message = message
        self.next = NEXT[kind]
        super().__init__(self.report())

    def report(self):
        return f"ERROR: {self.kind}: {self.message}\nNEXT: {self.next}"


def _binary_path(bin, env):
    environment = os.environ if env is None else env
    path = shutil.which(bin, path=environment.get("PATH", os.defpath))
    if path is None:
        raise OpencodeOpsError("binary", f"cannot find executable {bin!r} in the run environment")
    return str(Path(path).resolve())


def check_version(bin=BIN, env=None, timeout=30):
    """The version string of bin, or OpencodeOpsError("binary") when it cannot run.

    No build is refused for its version; MEASURED_VERSION is the build the
    manual records. Cached per resolved file and its mtime, so a binary
    replaced under the same name is probed again. Every builder calls it.
    """
    path = _binary_path(bin, env)
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise OpencodeOpsError("binary", f"{bin}: {exc}") from exc
    if key not in _VERSIONS:
        _VERSIONS[key] = probe_version(path, env=env, timeout=timeout)
    return _VERSIONS[key]


def probe_version(path, env=None, timeout=30):
    """`opencode --version` as x.y.z, ungated, or OpencodeOpsError("binary")."""
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True,
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OpencodeOpsError("binary", f"`{path} --version` failed: {exc}") from exc
    match = re.search(r"\d+\.\d+\.\d+", proc.stdout or "")
    if proc.returncode != 0 or not match:
        raise OpencodeOpsError("binary", f"`{path} --version` exit {proc.returncode}: "
                               f"{(proc.stdout or proc.stderr or '').strip()[:200]}")
    return match.group(0)


def permission_rules(permission=None):
    """The rule list a run carries: BASE_RULE, the caller's rules, then the
    DEFAULT_DENIES the caller's rules do not name.

    permission is a list of {"action", "resource", "effect"} rules in
    opencode 2.x's grammar, the last matching rule winning; None is no rules.
    A rule with an `ask` effect is a `permission` refusal: nobody answers an
    ask in an unattended run. The client reads only the rules it was given;
    a configuration of the owner's or the project's that adds agent rules
    after them is not handled (none existed on 2026-11-10, manual §6).
    """
    rules = [] if permission is None else permission
    if not isinstance(rules, list):
        raise OpencodeOpsError("argument", "permission must be a list of "
                               "{action, resource, effect} rules")
    checked = []
    for rule in rules:
        if (not isinstance(rule, dict) or set(rule) != {"action", "resource", "effect"}
                or not all(isinstance(rule[k], str) and rule[k] for k in rule)
                or rule["effect"] not in EFFECTS):
            raise OpencodeOpsError("argument", f"not an {{action, resource, effect}} rule "
                                   f"with effect in {EFFECTS}: {rule!r}")
        if rule["effect"] == "ask":
            raise OpencodeOpsError("permission", f"{rule['action']}/{rule['resource']} is ask "
                                   "in an unattended run")
        checked.append(dict(rule))
    named = {r["action"] for r in checked}
    return ([dict(BASE_RULE)] + checked
            + [{"action": a, "resource": "*", "effect": "deny"} for a in DEFAULT_DENIES if a not in named])


def config_env(env, rules):
    """env with CONFIG_ENV holding a configuration of `rules` and nothing else."""
    out = dict(os.environ if env is None else env)
    out[CONFIG_ENV] = json.dumps({"permissions": rules})
    return out


def run_command(prompt, cwd=None, model=MODEL, agent=None, permission=None, bin=BIN, env=None):
    """(argv, env) for `opencode run` on a private server.

    prompt is the message; cwd is the run's directory: 2.2.6 has no --dir and
    takes the directory from PWD, not from the process's cwd (manual §2), so
    the returned env carries PWD=cwd and the process starts there too; model is a `provider/model` id; agent
    selects an opencode agent such as "plan" (default build). permission is
    as for permission_rules(), and is checked before anything runs. The
    returned env is `env` (default os.environ) with CONFIG_ENV and PWD set; no
    file is written. Run argv with cwd=cwd and that env, then hand the result to
    read_output(proc.stdout, returncode=proc.returncode, stderr=proc.stderr).
    """
    if not prompt or not str(prompt).strip():
        raise OpencodeOpsError("argument", "the prompt is empty")
    if cwd is None or not Path(cwd).is_dir():
        raise OpencodeOpsError("argument", f"cwd must be an existing directory, got {cwd!r}")
    if not model or not str(model).strip():
        raise OpencodeOpsError("argument", "the model is empty")
    if agent is not None and not str(agent).strip():
        raise OpencodeOpsError("argument", "agent is an empty name")
    environment = config_env(env, permission_rules(permission))
    environment["PWD"] = str(Path(cwd).resolve())
    bin = _binary_path(bin, environment)
    check_version(bin, env=environment)
    agent = str(agent) if agent is not None else "build"
    cmd = [bin, "run", "--standalone", "--format", "json", "-m", str(model),
           "--agent", agent, "--", str(prompt)]
    return cmd, environment


def _subprocess_runner(argv, *, cwd, env, timeout):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def _dispatch(argv, cwd, env, timeout, runner, bin):
    try:
        code, out, err = runner(argv, cwd=cwd, env=env, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise OpencodeOpsError("timeout", f"no exit after {timeout}s") from exc
    except OSError as exc:
        raise OpencodeOpsError("binary", f"cannot execute {bin}: {exc}") from exc
    try:
        return read_output(out, returncode=code, stderr=err)
    except OpencodeOpsError as exc:
        if exc.kind != "protocol":
            raise
        raise OpencodeOpsError("protocol", f"{exc.message} (opencode {check_version(argv[0], env=env)}; "
                               f"the manual was measured on {MEASURED_VERSION})") from exc


def run(prompt, cwd, model=MODEL, agent=None, permission=None, timeout=TIMEOUT,
        bin=BIN, env=None, runner=None):
    """Run one `opencode run` and return its answer text, or raise.

    permission is as for permission_rules(); it travels inline in CONFIG_ENV.
    runner(argv, cwd=, env=, timeout=) -> (code, stdout, stderr) is for tests.
    """
    runner = runner or _subprocess_runner
    argv, environment = run_command(prompt, cwd=cwd, model=model, agent=agent,
                                    permission=permission, bin=bin, env=env)
    return _dispatch(argv, str(Path(cwd).resolve()), environment, timeout, runner, bin)


# ---- the prompt-only call --------------------------------------------------

PROMPT_ONLY_RULES = [dict(BASE_RULE)] + [
    {"action": a, "resource": "*", "effect": "deny"} for a in PROMPT_ONLY_DENIES]


def prompt_only(prompt, schema=None, *, model=None, timeout=TIMEOUT, bin=BIN, runner=None):
    """A prompt-only call: the model reaches nothing outside `prompt`.

    Without a schema, returns the answer text. With one (a JSON Schema dict),
    the schema goes into the prompt after the caller's, with
    SCHEMA_INSTRUCTION, since opencode takes no schema option; the whole
    answer text, stripped, must parse as one JSON object holding every
    property the schema's top-level `required` names, or it is a `payload`
    failure. Nothing further of the schema is checked.

    It runs on a private server with PROMPT_ONLY_RULES inline in CONFIG_ENV,
    in an empty working directory of its own outside any repository, under a
    HOME, an XDG_CONFIG_HOME and a TMPDIR of its own, so none of the owner's
    configuration, instruction files, MCP servers or plugins reach it. Every
    directory the call made is removed when it ends, whatever the outcome.
    model is one of PROMPT_ONLY_MODELS, the first when None. It signs in to
    nothing: OpenCode's free tier needs no login.
    """
    model = PROMPT_ONLY_MODELS[0] if model is None else model
    if model not in PROMPT_ONLY_MODELS:
        raise OpencodeOpsError("argument", f"model must be one of {PROMPT_ONLY_MODELS}, got {model!r}")
    if not prompt or not str(prompt).strip():
        raise OpencodeOpsError("argument", "the prompt is empty")
    if schema is not None and not isinstance(schema, dict):
        raise OpencodeOpsError("argument", "schema must be a JSON Schema object")
    message = str(prompt)
    if schema is not None:
        message += f"\n\n{SCHEMA_INSTRUCTION}\n{json.dumps(schema)}"
    runner = runner or _subprocess_runner
    root = Path(tempfile.mkdtemp(prefix="opencode-ops-prompt-"))
    try:
        home, xdg, work, tmp = root / "home", root / "config", root / "work", root / "tmp"
        for d in (home, xdg, work, tmp):
            d.mkdir()
        # PWD: 2.2.6 takes the run's directory from it, not from the process's
        # cwd. TMPDIR: the system text names <TMPDIR>/opencode "approved for
        # external access", so it is the call's own too (manual §2, §5).
        env = config_env(dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(xdg),
                              PWD=str(work.resolve()), TMPDIR=str(tmp.resolve())),
                         PROMPT_ONLY_RULES)
        bin_path = _binary_path(bin, env)
        check_version(bin_path, env=env)
        argv = [bin_path, "run", "--standalone", "--format", "json", "-m", model,
                "--agent", "build", "--", message]
        text = _dispatch(argv, str(work.resolve()), env, timeout, runner, bin)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    if schema is None:
        return text
    return schema_answer(text, schema)


def schema_answer(text, schema):
    """The answer text as one JSON object holding the schema's top-level required
    properties, or OpencodeOpsError("payload"). A fence or a lead-in sentence
    around the object is not unwrapped."""
    try:
        answer = json.loads(text.strip())
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise OpencodeOpsError("payload", f"the answer is not one JSON object: {text.strip()[:200]}")
    missing = [k for k in schema.get("required") or () if k not in answer]
    if missing:
        raise OpencodeOpsError("payload", f"the answer lacks required {missing}: {text.strip()[:200]}")
    return answer


# ---- reading what a run produced ------------------------------------------

def iter_events(stdout):
    """Each JSON object event of a `--format json` stream, skipping blanks."""
    yield from _parse_outcome(0, stdout, "").events


def _error_text(event):
    """The message of an error event. 2.2.6 writes {"type", "message"}, e.g.
    provider.no-route "Model unavailable: ..." (manual §7); 1.18.35 nested the
    provider's JSON in data.responseBody, which is still unwrapped."""
    err = event.get("error") if isinstance(event, dict) else None
    if isinstance(err, dict) and isinstance(err.get("type"), str) and isinstance(err.get("message"), str):
        return err["message"]
    if isinstance(err, dict):
        data = err.get("data") or {}
        body = data.get("responseBody") if isinstance(data, dict) else None
        if isinstance(body, str):
            try:
                inner = json.loads(body)
                error = inner.get("error") if isinstance(inner, dict) else None
                msg = error.get("message") if isinstance(error, dict) else None
                if msg:
                    return str(msg)
            except ValueError:
                pass
        msg = (data.get("message") if isinstance(data, dict) else None) or err.get("message")
        if msg:
            return str(msg)
        return json.dumps(err)[:400]
    return str(err)[:400] if err else ""


@dataclass(frozen=True)
class _Outcome:
    returncode: int
    stdout: str
    stderr: str
    events: tuple
    parse_failure: str | None
    errors: tuple
    answer: str


@dataclass(frozen=True)
class _Failure:
    kind: str
    reason: str


def _parse_outcome(returncode, stdout, stderr):
    """Parse once, retaining errors even beside text or malformed lines."""
    events = []
    errors = []
    texts = []
    parse_failure = None
    for line in (stdout or "").split("\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            if parse_failure is None:
                parse_failure = f"a stdout line is not JSON: {line.strip()[:200]}"
            continue
        if not isinstance(event, dict):
            if parse_failure is None:
                parse_failure = f"a stdout line is not a JSON object: {line.strip()[:200]}"
            continue
        events.append(event)
        if event.get("type") == "error":
            errors.append(_error_text(event))
        elif event.get("type") == "text":
            part = event.get("part")
            text = part.get("text") if isinstance(part, dict) else None
            if isinstance(text, str):
                texts.append(text)
            elif parse_failure is None:
                parse_failure = "a text event has no string part.text"
    return _Outcome(returncode, stdout or "", stderr or "", tuple(events),
                    parse_failure, tuple(errors), "".join(texts).strip())


def _classify(outcome):
    """One ordered decision shared by hole(), run() and read_output()."""
    # Error events always fail, including exit 0 with partial answer text.
    # Neither parse diagnostics nor answer text can override process failure.
    if outcome.errors or outcome.returncode != 0:
        messages = outcome.errors if outcome.errors else (
            outcome.stderr.strip(), outcome.stdout.strip())
        kind = "exit"
        if ORIGIN_REFUSAL_MESSAGE in messages:
            kind = "origin-refused"
        elif any(message in QUOTA_MESSAGES for message in messages):
            kind = "usage-limit"
        details = []
        if outcome.errors:
            details.append(f"error event: {outcome.errors[-1] or 'no message'}")
        if outcome.stderr.strip():
            tail = " | ".join(outcome.stderr.strip().splitlines())[-400:]
            details.append(f"stderr: {tail}")
        elif not outcome.errors and outcome.stdout.strip():
            details.append(f"stdout: {outcome.stdout.strip()[:400]}")
        reason = f"exit {outcome.returncode}"
        if details:
            reason += ": " + "; ".join(details)
        return _Failure(kind, reason)
    if outcome.parse_failure is not None:
        return _Failure("protocol", outcome.parse_failure)
    if not outcome.answer:
        return _Failure("payload", "exit 0 without answer text")
    return None


def hole(returncode, stdout, stderr):
    """Reason string or None, using the same parsed decision as run().

    Error event -> failure at any exit status; non-zero exit -> exact
    measured provider refusal or process failure; only exit 0 can be a
    protocol failure. Exit 0 without answer text is a payload failure.
    """
    failure = _classify(_parse_outcome(returncode, stdout, stderr))
    return failure.reason if failure is not None else None


def read_output(stdout, *, returncode=0, stderr=""):
    """The answer text of a `--format json` stream: joined `text` parts.

    A process-owning caller passes the exit code and stderr as well: process
    failure cannot be hidden by valid or partial text. The default retains
    the stream-only interface for an already checked exit-0 process.
    """
    outcome = _parse_outcome(returncode, stdout, stderr)
    failure = _classify(outcome)
    if failure is not None:
        raise OpencodeOpsError(failure.kind, failure.reason)
    return outcome.answer
