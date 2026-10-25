#!/usr/bin/env python3
"""The one place a caller in another skill learns how to call opencode.

A caller chooses only what the run means: the prompt, the working directory,
the agent, a model other than the pin, and a permission map. The rest is
decided here and cannot be overridden from a call: the binary's version, the
model pin, `--format json`, the argv, how the stream is read and what counts
as a failure.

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
from dataclasses import dataclass
from pathlib import Path

# Every dispatch pins the model. A bare `opencode run` without -m inherits
# the `model` key of the resolved config (openrouter/sakana/fugu-ultra on
# this machine on 2026-10-07), so the pin is the only receipt that the run
# used the contributor-free model.
MODEL = "opencode/muse-spark-1.3-contributor-free"

# The exact build every fact in ../reference/opencode-manual.md was measured
# on. Move it only after re-measuring the manual's ledger on the new build.
TESTED_VERSION = "1.18.35"

BIN = "opencode"

TIMEOUT = 600

_VERSIONS = {}

# Exact unwrapped provider message measured on 2026-10-07, opencode 1.18.35
# (manual §7). No quota message was observed: recognition stays disabled
# until a measured message is recorded there. Do not infer it from keywords.
ORIGIN_REFUSAL_MESSAGE = (
    "Error from provider (Console): OpenCode's free tier can only be used from within OpenCode"
)
QUOTA_MESSAGES = frozenset()

# What each failure kind means for the caller's next move.
NEXT = {
    "version": "measure the manual's ledger against that binary and move "
               "TESTED_VERSION, or pass the tested binary as bin",
    "binary": "install opencode or pass the path of the tested binary as bin",
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "permission": "choose explicit allow/deny rules for the named tool and paths; "
                  "use permission_env() for the process environment and deny task "
                  "access (unattended child permissions are not verified); "
                  "inspect `opencode debug agent <agent>` in the run directory",
    "probe": "run `opencode debug agent <agent>` in the run directory with the run "
             "environment; fix the agent name or project config it reports, or "
             "re-measure the manual if its output is not the measured shape",
    "auth": "ask the owner to run `opencode auth login` once; nothing here signs in",
    "origin-refused": "the free tier refused this client origin, not the quota: "
                      "wait, retry once; if it repeats, fall back to a paid model. "
                      "Do not re-login; this is not an auth failure",
    "usage-limit": "the free-tier allowance is spent or throttled; wait and "
                   "retry once, or fall back to a paid model",
    "exit": "keep stdout and stderr and resolve the reported process/provider "
            "failure before deciding whether to retry",
    "protocol": "keep stdout and stderr; the stream is not what the tested "
                "opencode writes, so re-measure the manual",
    "payload": "the run completed but wrote no answer text; keep stdout "
               "and re-measure the manual",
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
    """The version string of bin, or OpencodeOpsError unless it is tested.

    Tested is exactly TESTED_VERSION. Cached per resolved file and its mtime,
    so a binary replaced under the same name is probed again. Every builder
    here calls it.
    """
    path = _binary_path(bin, env)
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise OpencodeOpsError("binary", f"{bin}: {exc}") from exc
    if key in _VERSIONS:
        return _VERSIONS[key]
    version = probe_version(path, env=env, timeout=timeout)
    if version != TESTED_VERSION:
        raise OpencodeOpsError("version", f"found opencode {version} at {path}; "
                               f"tested {TESTED_VERSION}")
    _VERSIONS[key] = version
    return version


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


def run_command(prompt, cwd=None, model=MODEL, agent=None, bin=BIN, env=None):
    """argv for `opencode run`. Checks version and resolved permissions.

    prompt is the message; cwd is the run's directory (--dir, absolute and
    existing); model is a `provider/model` id; agent selects an opencode
    agent such as "plan" (default build). The stream is always `--format json`.
    A process-owning caller supplies the same env to this builder and its
    subprocess: env = permission_env(os.environ, permission). The builder
    refuses inherited ask rules and unverified child access before dispatch.
    Pass the completed process to read_output(proc.stdout,
    returncode=proc.returncode, stderr=proc.stderr) to judge its outcome.
    """
    if not prompt or not str(prompt).strip():
        raise OpencodeOpsError("argument", "the prompt is empty")
    if cwd is None or not Path(cwd).is_dir():
        raise OpencodeOpsError("argument", f"cwd must be an existing directory, got {cwd!r}")
    cwd = str(Path(cwd).resolve())
    if not model or not str(model).strip():
        raise OpencodeOpsError("argument", "the model is empty")
    if agent is not None and not str(agent).strip():
        raise OpencodeOpsError("argument", "agent is an empty name")
    env = dict(os.environ if env is None else env)
    agent = str(agent) if agent is not None else "build"
    bin = _binary_path(bin, env)
    check_version(bin, env=env)
    check_permissions(bin, cwd=cwd, agent=agent, env=env)
    cmd = [bin, "run", "--format", "json", "-m", str(model)]
    cmd += ["--agent", agent, "--dir", cwd, "--", str(prompt)]
    return cmd


def permission_env(env, permission):
    """Build an unattended environment; never silently accept ask rules.

    The key carries the same JSON as the `permission` object of opencode.json
    and lands in the resolved config (measured with `opencode debug config`
    on 2026-10-07). Deny rules in it hold even under --auto, which the client
    never passes. None preserves the inherited OPENCODE_PERMISSION map.
    Task access defaults to deny here, rather than asking the caller to
    remember its JSON grammar. Resolved agent/config defaults are checked
    separately by run_command(), since they can override this map.
    """
    out = dict(env)
    try:
        if permission is None:
            permission = json.loads(out.get("OPENCODE_PERMISSION", "{}"))
        if not isinstance(permission, dict):
            raise ValueError("expected a permission object")
        policy = dict(permission)
        policy.setdefault("task", "deny")
        for tool, value in policy.items():
            if not isinstance(tool, str) or not tool:
                raise ValueError("permission names must be non-empty strings")
            actions = value.items() if isinstance(value, dict) else [("*", value)]
            for pattern, action in actions:
                if not isinstance(pattern, str) or not isinstance(action, str) or action not in {"allow", "deny", "ask"}:
                    raise ValueError(f"invalid permission action for {tool!r}/{pattern!r}")
                if action == "ask":
                    raise OpencodeOpsError("permission", f"{tool}/{pattern} is ask in an unattended run")
        inline = json.dumps(policy)
    except (TypeError, ValueError) as exc:
        raise OpencodeOpsError("argument", f"permission is not a JSON object: {exc}") from exc
    out["OPENCODE_PERMISSION"] = inline
    return out


def _check_unattended_rules(rules):
    """Conservatively prove no ask or child access in the resolved rules.

    OpenCode uses the last matching rule. Only exact and universal coverage
    is proved here; a more elaborate shadowed ask is refused for the caller
    to replace with explicit allow/deny. No Python glob approximation decides
    whether an unattended permission is safe.
    """
    if not isinstance(rules, list) or not rules:
        raise OpencodeOpsError("probe", "resolved agent has no permission rule list")
    for rule in rules:
        if (not isinstance(rule, dict)
                or any(not isinstance(rule.get(k), str) or not rule[k]
                       for k in ("permission", "pattern", "action"))
                or rule["action"] not in {"allow", "deny", "ask"}):
            raise OpencodeOpsError("probe", "unrecognized resolved permission rule")
    if not any(r["permission"] == r["pattern"] == "*" and r["action"] != "ask"
               for r in rules):
        raise OpencodeOpsError("permission", "unmatched tools have no explicit allow/deny fallback")

    def covered(rule, later):
        return (later["permission"] in ("*", rule["permission"])
                and later["pattern"] in ("*", rule["pattern"]))

    for i, rule in enumerate(rules):
        if rule["action"] == "ask" and not any(
                later["action"] != "ask" and covered(rule, later)
                for later in rules[i + 1:]):
            raise OpencodeOpsError("permission", f"resolved {rule['permission']}/{rule['pattern']} "
                                   "may ask in an unattended run")

    # A task denial must cover every child, including unknown/custom names.
    # Treat wildcard tool names conservatively as possibly matching task.
    task_deny = False
    for rule in reversed(rules):
        tool = rule["permission"]
        if tool != "task" and "*" not in tool and "?" not in tool:
            continue
        if rule["action"] != "deny":
            raise OpencodeOpsError("permission", "task access may allow unverified unattended children")
        if tool in ("task", "*") and rule["pattern"] == "*":
            task_deny = True
            break
    if not task_deny:
        raise OpencodeOpsError("permission", "task access lacks a deny rule covering every child")


def check_permissions(bin=BIN, *, cwd, agent, env, timeout=30):
    """Refuse unattended gaps after OpenCode resolves inherited agent rules.

    This is a local debug probe, with the exact dispatch directory/environment;
    it does not run a model. Do not cache: project and agent config can change.
    """
    try:
        proc = subprocess.run([bin, "debug", "agent", agent], cwd=cwd, env=env,
                              capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OpencodeOpsError("probe", f"cannot resolve agent permissions: {exc}") from exc
    if proc.returncode != 0:
        raise OpencodeOpsError("probe", f"permission probe exited {proc.returncode}: "
                               f"{(proc.stderr or proc.stdout).strip()[:400]}")
    try:
        resolved = json.loads(proc.stdout)
    except ValueError as exc:
        raise OpencodeOpsError("probe", "permission probe did not return JSON") from exc
    if not isinstance(resolved, dict) or resolved.get("name") != agent:
        raise OpencodeOpsError("probe", f"permission probe did not resolve agent {agent!r}")
    _check_unattended_rules(resolved.get("permission"))


def _subprocess_runner(argv, *, cwd, env, timeout):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def run(prompt, cwd, model=MODEL, agent=None, permission=None, timeout=TIMEOUT,
        bin=BIN, env=None, runner=None):
    """Run one `opencode run` and return its answer text, or raise.

    runner(argv, cwd=, env=, timeout=) -> (code, stdout, stderr) is for tests.
    permission is inlined as OPENCODE_PERMISSION (see permission_env).
    """
    runner = runner or _subprocess_runner
    environment = permission_env(os.environ if env is None else env, permission)
    argv = run_command(prompt, cwd=cwd, model=model, agent=agent, bin=bin,
                       env=environment)
    directory = str(Path(cwd).resolve())
    try:
        code, out, err = runner(argv, cwd=directory,
                                env=environment,
                                timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise OpencodeOpsError("timeout", f"no exit after {timeout}s") from exc
    except OSError as exc:
        raise OpencodeOpsError("binary", f"cannot execute {bin}: {exc}") from exc
    return read_output(out, returncode=code, stderr=err)


# ---- reading what a run produced ------------------------------------------

def iter_events(stdout):
    """Each JSON object event of a `--format json` stream, skipping blanks."""
    yield from _parse_outcome(0, stdout, "").events


def _error_text(event):
    err = event.get("error") if isinstance(event, dict) else None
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
