#!/usr/bin/env python3
"""The one place a caller in another skill learns how to call codex.

harness/workers reaches this file through a relative symlink,
`harness/workers/scripts/codex_client.py ->
../../../skills/codex-ops/scripts/client.py`.

A caller chooses only what the run means: the prompt, the access level, the
working directory, a fresh thread or a resume, and an optional schema. A
workflow role also passes its `choice`, the model and effort that take the
place of the pin (docs/specs/model-choice.md); every other dispatch runs on the
pin. The rest is decided here and cannot be overridden from a call: depth 0,
the auth home, stdin, the strict schema, the argv, how the stream is read and
what counts as a failure. No build is refused for its
version; the manual records the build its facts were measured on, and a run
whose result is not that shape is a `protocol` failure naming the build.

    prompt_only()               a prompt-only call: the model reaches nothing
                                outside the prompt; returns the answer
    prompt_chosen()             the same on a chosen model and effort; returns
                                the Run and what its rollout recorded
    run_exec()                  runs codex exec and returns a Run, or raises
    exec_argv() + outcome()     the same, for a caller that owns the process
    isolated_profile()          the permissions profile that closes reads too;
                                exec_argv(access=ISOLATED, profile=) selects it
    tui_args()                  argv after `codex` for a herdr pane worker
    hooks_list()                the hooks a session with given argv would have
    find_thread(), queue_argv() find a pane worker's thread and queue to it
    update_codex()              bring a Homebrew codex up to date

Access modes (the allowed values are in ACCESS): READ_ONLY disables network;
READ_ONLY_NETWORK permits outbound network and live native web search with
no writable filesystem roots; WEB_NO_SHELL removes the shell command tool.
WORKSPACE_WRITE permits edits inside cwd;
BYPASS relies on containment outside Codex. These modes leave reads open to the
whole disk. READ_CWD_WEB reads only the cwd besides what isolated_profile()
lets every profile read, writes nothing, has no network and searches the web
live; it has no local image tool and runs with isolated homes through
run_exec(). ISOLATED restricts reads too: isolated_profile(name, home=,
writable=, readable=) writes a profile in the home the run loads, selected by
exec_argv(access=ISOLATED, profile=name, home=). The caller owns that process
and removes its profile afterwards; run_exec() refuses ISOLATED.
Under any sandbox, a path outside cwd fails quietly, so a caller keeps the
run's inputs and outputs inside cwd.

queue_argv_unchecked() and usage_argv_unchecked() are the only builders that
do not probe the binary; the Supervisor judges their observed results.

Every refusal and failure is a CodexOpsError whose report() is an ERROR line
and a NEXT line. Measured facts and their dates are in
../reference/codex-manual.md; scripts/remeasure.py re-measures them.
"""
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

# Every dispatch pins the model, except a workflow role's, which passes its
# chosen model and effort (d-ah-20261203-003916, d-ah-20261203-135445, partly
# superseded by d-ah-20261203-224914). Other herdr panes use high effort
# (d-ah-20261119-175814; d-ah-20261119-181603). A bare run inherits
# ~/.codex/config.toml and nothing in the stream names the model or effort.
MODEL = "gpt-6.2-sol"
EFFORT = "medium"
TUI_EFFORT = "high"

# Post-turn compaction threshold, percent of the context window. The pinned
# model's window is 500000 and the effective ceiling is 95% of it, so 90
# compacts as late as still leaves headroom: about 450000
# against 475000 (remeasure.py checks both numbers).
COMPACT_PERCENT = 90

READ_ONLY = "read-only"
READ_ONLY_NETWORK = "read-only-network"
WEB_NO_SHELL = "web-no-shell"
READ_CWD_WEB = "read-cwd-web"
WORKSPACE_WRITE = "workspace-write"
BYPASS = "bypass"
# ISOLATED is not a --sandbox level. The legacy levels leave reads open to
# the whole disk (asked codex itself, then
# measured 2026-10-06 on 0.160.1: a file under $HOME, the live tree and a
# symlink out of the cwd were all read under workspace-write). A named
# permissions profile closes reads as well: `:root` denied, `:minimal` (the
# runtime's own exceptions) and the codex binary's prefix readable, the paths
# the caller names writable, network off. isolated_profile() writes it as
# <home>/<name>.config.toml and exec_argv(access=ISOLATED, profile=name)
# selects it with -p, without --sandbox, because that flag picks the legacy
# levels over the profile. Measured with `codex sandbox -P` and a live
# `codex exec -p` on the same day: the three read probes denied, the cwd
# readable and writable, writes outside and DNS denied.
ISOLATED = "isolated"
ACCESS = (READ_ONLY, READ_ONLY_NETWORK, WEB_NO_SHELL, READ_CWD_WEB, WORKSPACE_WRITE, BYPASS, ISOLATED)
# A named permissions policy separates filesystem and network access
# without selecting a legacy sandbox level (measured on 0.161.0;
# see the manual §6). Pin the whole policy, including temp roots, so the
# model has no writable filesystem roots. CLI output/session files are
# written by codex itself outside that model-command sandbox.
READ_ONLY_NETWORK_ARGS = (
    "-c", 'default_permissions="codex_ops_read_only_network"',
    "-c", 'permissions={codex_ops_read_only_network={filesystem={":root"="read",'
          '":slash_tmp"="read",":tmpdir"="read"},network={enabled=true}}}',
    "-c", 'web_search="live"',
)
# Removes the command tool, including unified exec (remeasure.py --live).
NO_SHELL_ARGS = ("--disable", "shell_tool")
NO_IMAGE_ARGS = ("--disable", "view_image")
# READ_CWD_WEB's profile, which run_exec() writes in the call's own home. The
# shell tool stays: it is what lists, searches and reads the cwd.
READ_CWD_WEB_PROFILE = "codex_ops_read_cwd_web"
BYPASS_FLAG = "--dangerously-bypass-approvals-and-sandbox"
PROFILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
# What every isolated profile reads besides the caller's paths. Without the
# binary's own prefix the fs sandbox helper cannot exec codex and the session
# fails to start ("execvp() of '/opt/homebrew/bin/codex' failed: Operation not
# permitted", measured 2026-10-06 on 0.160.1).
MINIMAL_READ = ":minimal"

# The build the manual's newest facts were measured on (manual §1). It is a
# record, not a gate: check_version() refuses no build for its version, and a
# result that is not the recorded shape is a `protocol` failure naming the
# build found (docs/specs/ops-clients.md).
MEASURED_VERSION = "0.167.0"

# The TUI offers "Update now (runs `brew upgrade --cask codex`)" as its
# default first screen, and the first Enter a herdr prompt sends picks it:
# codex exits into brew and the rest of the brief lands in the shell
# (measured 2026-10-03 on 0.159.3, 0.160.0 pending). Updating is
# update_codex()'s job, which the Supervisor calls hourly.
UPDATE_ARGS = ("-c", "check_for_update_on_startup=false")
CASK = "codex"

# Depth 0 (d-ah-20260930-134221). `agents.enabled=false` wins over the
# catalogue's per-model multi_agent_version and over a resumed thread's, but
# only while the multi_agent_v2 feature is off. `--disable multi_agent` costs
# nothing and is kept.
DEPTH0_ARGS = ("-c", "agents.enabled=false",
               "--disable", "multi_agent_v2",
               "--disable", "multi_agent")

# A workflow role runs the provider, model and effort its choice names, at
# standard speed (docs/specs/model-choice.md item 1): the fast and ultrafast
# controls are off, `service_tier=default` is codex's value for standard
# routing, so neither the owner's config.toml nor the catalog's default tier
# reaches the role, and a pane worker never shows the rate-limit model picker
# whose first item switches the session to another model.
CHOICE_ARGS = ("-c", "features.fast_mode=false",
               "-c", "features.ultrafast_mode=false",
               "-c", "service_tier=default",
               "-c", "notice.hide_rate_limit_model_nudge=true")

# The plugin and MCP surface an exec worker does not need (d-ah-20261005-000855,
# see the manual §7). Measured 2026-10-03 against the default and against
# --ignore-user-config: this removes the plugin-install and MCP-resource tools
# and keeps the owner's skill disables, where --ignore-user-config dropped
# them and put 13 skills into the context. The node_repl key names a server
# in the owner's config.toml, so it is passed only while that server is
# configured: on a config without it, the -c alone defines a server with no
# transport and codex refuses to start ("invalid transport", measured
# 2026-10-05 on 0.160.0 after the server left the owner's config).
TOOL_ARGS = ("--disable", "plugins", "--disable", "apps")
NODE_REPL_OFF = ("-c", "mcp_servers.node_repl.enabled=false")


def has_node_repl(home=None):
    """True while the config.toml of `home` (default: codex_home()) defines mcp_servers.node_repl.

    The home is the one the run will use: a caller that relocates it through
    auth_env(env, home=...) runs codex against that config.toml, not the
    process's, and the override alone defined a transport-less server there
    (measured 2026-10-06 on 0.160.1, with a dedicated caller home).
    """
    try:
        with open(Path(home or codex_home()) / "config.toml", "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return False
    return isinstance((data.get("mcp_servers") or {}).get("node_repl"), dict)


def tool_args(home=None):
    """TOOL_ARGS, plus NODE_REPL_OFF while node_repl is configured in `home`."""
    return list(TOOL_ARGS) + (list(NODE_REPL_OFF) if has_node_repl(home) else [])

EVENT_THREAD = "thread.started"
EVENT_TURN_COMPLETED = "turn.completed"
EVENT_TURN_FAILED = "turn.failed"
EVENT_ERROR = "error"

STDIN_NOTICE = "Reading additional input from stdin"
TIMEOUT = 1800

# What each failure kind means for the caller's next move.
NEXT = {
    "update": "brew could not upgrade codex; the message carries its output. "
              "The installed build is unchanged",
    "binary": "install codex or pass the path of a working codex binary as bin",
    "argument": "fix the call as the ERROR line says; the client does not guess",
    "schema": "express that part of the schema without the named keyword "
              "(anyOf, or a flatter object); Structured Outputs refuses it",
    "schema-refused": "the API refused a schema strict_schema() passed: add the "
                      "construct to UNSUPPORTED in client.py and remeasure",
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
    """A dispatch this module refused, or a run that failed.

    kind is a key of NEXT. run carries what a failed run did produce (thread
    id, usage), or None when nothing was launched.
    """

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
    """What one codex exec produced."""
    code: int = 0
    stdout: str = ""
    stderr: str = ""
    thread_id: str | None = None
    usage: list = field(default_factory=list)
    payload: object = None   # the -o answer: parsed JSON with a schema, text without


def codex_home():
    """The real codex home: $CODEX_HOME, else ~/.codex of the real HOME."""
    env = os.environ.get("CODEX_HOME")
    return Path(env) if env else Path.home() / ".codex"


def auth_env(env, home=None):
    """env with CODEX_HOME pinned to the real codex home.

    A caller that isolates HOME would otherwise hide auth.json, and codex
    answers "Not logged in". The owner's config.toml, AGENTS.md, hooks,
    rules and MCP servers load with it, as on any codex run.
    """
    out = dict(env)
    out["CODEX_HOME"] = str(home or codex_home())
    return out


def binary_prefixes(bin="codex"):
    """The directories the sandbox must read for codex to exec itself: the
    directory of `bin` on PATH and of its resolved target, deduplicated."""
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
    """Write <home>/<name>.config.toml selecting a permissions profile that
    closes reads, and return its path. Select it with exec_argv(access=ISOLATED,
    profile=name, home=home).

    The profile denies `:root` and `:slash_tmp`, reads `:minimal` and the
    codex binary's prefixes, reads `readable`, writes `writable` and turns
    network off. The cwd is among `writable`, or among `readable` for a run
    that writes nothing. Nothing else is reachable: no $HOME, no
    /tmp, no live tree. A `.git` under a writable path stays read-only unless
    named in `writable` itself (measured 2026-10-06). Paths must be absolute.
    The caller removes the file when the run ends; one name per concurrent
    run, since the home is shared.
    """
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
    # :slash_tmp is granted by default even under a denied :root (a /tmp file
    # was read until the token was denied, measured 2026-10-06); the user temp
    # directory under /var/folders is not, and :tmpdir follows the process's
    # TMPDIR, which a caller points into a writable path or leaves alone.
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
    """Where update_codex() keeps its lock: $CODEX_OPS_STATE, else ~/.local/state/codex-ops."""
    env = os.environ.get("CODEX_OPS_STATE")
    return Path(env) if env else Path.home() / ".local" / "state" / "codex-ops"


def check_version(bin="codex", env=None, timeout=30):
    """The version string of bin, or CodexOpsError("binary") when it cannot run.

    No build is refused for its version (docs/specs/ops-clients.md): the
    manual records the build its facts were measured on (MEASURED_VERSION),
    and a result that is not that shape is the call's `protocol` failure.
    Cached per resolved file and its mtime, so a binary replaced under the
    same name is probed again. Every builder here calls it.
    """
    path = shutil.which(bin) or bin
    try:
        key = (os.path.realpath(path), os.stat(path).st_mtime_ns)
    except OSError as exc:
        raise CodexOpsError("binary", f"{bin}: {exc}") from exc
    if key not in _VERSIONS:
        _VERSIONS[key] = probe_version(path, env=env, timeout=timeout)
    return _VERSIONS[key]


def probe_version(path, env=None, timeout=30):
    """`codex --version` as x.y.z, ungated, or CodexOpsError("binary")."""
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
    """The resolved path of bin when Homebrew's codex cask installed it, else None."""
    path = shutil.which(bin)
    if not path:
        return None
    real = os.path.realpath(path)
    return real if f"/Caskroom/{CASK}/" in real else None


def update_codex(bin="codex", command=_command):
    """Upgrade a Homebrew codex when brew has a newer build.

    Returns {"before", "after", "upgraded"} or {"skipped": why}; raises
    CodexOpsError("update") when brew fails and ("binary") when
    probe_version() cannot run the binary. It neither re-measures nor records
    the build: no build is refused for its version, and remeasure.py stays
    the way to re-measure the manual. One update at a time, under a lock file.
    brew runs under no time limit, so an upgrade is never cut off halfway
    (docs/specs/model-choice.md item 6).
    """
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
        # brew also exits 1 when the cask it was asked about is outdated.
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
    """(model, effort) of a role's choice, a mapping with `model` and `effort`."""
    if not isinstance(choice, dict) or not choice.get("model") or not choice.get("effort"):
        raise CodexOpsError("argument", f"a role choice needs a model and an effort, got {choice!r}")
    return str(choice["model"]), str(choice["effort"])


def exec_argv(prompt, *, access, cwd, schema_path=None, last_message_path=None,
              resume=None, bin="codex", home=None, profile=None, prompt_stdin=False,
              load_user_config=True, choice=None):
    """argv for `codex exec`, or `codex exec resume <id>`. Checks the version.

    For a caller that runs the process itself: run it with cwd=cwd and
    env=auth_env(...), then hand the result to outcome(). By default the
    prompt is the final argv element and stdin should be closed. A caller
    that relocates the home passes the same `home` here as to auth_env, so
    the argv is read against the config.toml the run will load (see has_node_repl).

    prompt_stdin=True puts `-` in argv instead of the prompt; the caller must
    send the prompt as UTF-8 on stdin and close it. run_exec() uses this form
    so large prompts do not consume the operating system's argv budget.
    A bare reviewer can set load_user_config=False to omit local config,
    rules, hooks and project instructions.
    choice, a mapping with `model` and `effort`, is a workflow role's choice: it
    takes the place of the pin, with CHOICE_ARGS (standard speed, no rate-limit
    model picker).

    `exec resume` takes neither --sandbox nor -C, and runs in the process cwd
    rather than the one the session opened in (measured 2026-10-03), so the
    sandbox goes through -c and the cwd only through the process.

    access=ISOLATED needs `profile`, the name isolated_profile() wrote under
    `home`; it is selected with -p and no --sandbox. The resume form with a
    profile is unmeasured.

    READ_ONLY_NETWORK selects the client's named read-only filesystem policy
    with outbound network and live native search; no legacy sandbox flag may
    override that policy. WEB_NO_SHELL adds NO_SHELL_ARGS to remove the shell
    command tool. READ_CWD_WEB selects with -p the profile run_exec() wrote in
    the isolated home its caller supplies, searches the web live, disables the
    local image tool and loads no local config, rules, hooks or project
    instructions.
    """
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
    # Absolute, because the process also starts in cwd: a relative -C would
    # resolve a second time from there.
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
    # Callers choose their cwd on purpose, including non-git directories,
    # which codex refuses without this flag.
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
            # Not with a profile of the isolated home, which holds no user config.
            cmd += ["--ignore-user-config"]
    if not resume:
        cmd += ["-C", str(cwd)]
    cmd.append("-" if prompt_stdin else str(prompt))
    return cmd


def tui_args(bin="codex", choice=None):
    """Arguments after `codex` for an interactive worker in a herdr pane.

    The pins, depth 0, and approvals and sandbox bypassed: nobody sits at the
    pane (d-ah-20260930-034248). The startup update prompt is off
    (UPDATE_ARGS); the Supervisor updates codex hourly. A workflow role passes
    its `choice` (model and effort), which takes the place of the pin and adds
    CHOICE_ARGS. Checks the version.
    """
    check_version(bin)
    if choice is not None:
        model, effort = _choice(choice)
        return (_pins(effort, model) + list(CHOICE_ARGS) + list(DEPTH0_ARGS) + list(UPDATE_ARGS)
                + [BYPASS_FLAG])
    return _pins(TUI_EFFORT) + list(DEPTH0_ARGS) + list(UPDATE_ARGS) + [BYPASS_FLAG]


HOOKS_LIST_TIMEOUT = 60


def hooks_list(args, cwd):
    """The app server's `hooks/list` entry for `cwd`, asked with `args`, the
    argv after `codex` a session there would be launched with: a dict holding
    `hooks`, `warnings` and `errors` (manual §13). Each hook has `key`,
    `source`, `eventName`, `command`, `enabled`, `trustStatus` and
    `currentHash`. Owns one app server and ends it; no turn is run.
    """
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


# A pane worker takes no typed prompt: codex 0.162.0's TUI leaves a typed
# line in the composer when Enter arrives (measured 2026-10-09 in a pty, the
# line typed at once or key by key, Enter as CR or CSI 13u), while a prompt
# on the command line and `codex queue` both start a turn
# (d-ah-20261009-120938). So the first prompt is the last argument after
# tui_args(), the thread is found by a string unique to that prompt in its
# rollout, and every later prompt is queued to that thread. A TUI writes no
# rollout before its first turn.
ROLLOUT_HEAD_LINES = 40
QUEUE_TIMEOUT = 60
_ROLLOUT_ID = re.compile(
    r"rollout-.*-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$")


def find_thread(needle, *, since, home=None):
    """The id of the one thread whose rollout opening holds `needle`, or None.

    Reads only rollouts modified at or after `since` (epoch seconds), and only
    their first ROLLOUT_HEAD_LINES lines, where the first user message is.
    More than one match is a CodexOpsError: the needle was not unique.
    """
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
    """argv that queues `message` to a pane worker's thread. Checks the version."""
    if not thread:
        raise CodexOpsError("argument", "queue_argv needs a thread id")
    check_version(bin)
    return [bin, "queue", "--thread", thread, "--message", message]



def queue_argv_unchecked(thread, message, bin="codex"):
    """Supervisor queue operation; deliberately does not gate on a build version."""
    if not thread:
        raise CodexOpsError("argument", "queue_argv_unchecked needs a thread id")
    return [bin, "queue", "--thread", thread, "--message", message]


def usage_argv_unchecked(bin="codex"):
    """Supervisor-owned app-server, solely for account/rateLimits/read."""
    return [bin, "app-server"]

def _subprocess_runner(argv, *, cwd, env, timeout, input):
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True,
                          input=input, timeout=timeout, check=False)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


def run_exec(prompt, *, access, cwd, schema=None, resume=None, timeout=TIMEOUT,
             bin="codex", env=None, runner=None, load_user_config=True,
             scratch_dir=None, choice=None):
    """Run one codex exec and return its Run, or raise CodexOpsError.

    schema is a plain JSON Schema dict; it goes through strict_schema() and
    Run.payload is the parsed answer. Without it, Run.payload is the answer
    text. The prompt is sent as UTF-8 bytes on stdin, which is then closed.
    runner(argv, cwd=, env=, timeout=, input=) -> (code, stdout, stderr) is for
    tests; input is the encoded prompt and stdout/stderr are strings.
    READ_CWD_WEB uses disposable homes holding only the caller's login at
    startup and its permissions profile; it starts a fresh thread only.
    The caller can supply a scratch_dir to own the placement of temporary files.
    choice is a workflow role's choice (see exec_argv).

    A Run means the turn completed and wrote its answer. It does not mean the
    task succeeded: a command the sandbox refused still ends in exit 0, so the
    caller checks its own postcondition.
    """
    if access == ISOLATED:
        # the profile lives in the home the run loads; run_exec runs on the
        # owner's, which no caller writes profiles into. Own the process:
        # isolated_profile() + exec_argv(..., home=) + outcome().
        raise CodexOpsError("argument", "run_exec does not take access=ISOLATED; use exec_argv with a profile")
    if access == READ_CWD_WEB and resume is not None:
        # The profile and the rollout go with the call's home.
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
            if cwd and Path(cwd).is_dir():  # exec_argv refuses any other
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
    """outcome(), with a `protocol` failure naming the build that produced it."""
    try:
        return outcome(code, out, err, answer, structured=structured)
    except CodexOpsError as exc:
        if exc.kind != "protocol":
            raise
        raise CodexOpsError("protocol", f"{exc.message} (codex {check_version(bin)}; "
                            f"the manual was measured on {MEASURED_VERSION})", exc.run) from exc


# ---- the prompt-only call --------------------------------------------------

# What prompt_only() removes on top of an ISOLATED run: the command tool, the
# web search tool (web_search defaults to "cached", which keeps it; config
# reference docs) and view_image, which opens a local image by path and is on
# by default (features.view_image). apply_patch stays, confined by the
# profile to the call's empty working directory, and so do the MCP-resource
# tools, with no MCP server configured behind them (manual §12).
PROMPT_ONLY_ARGS = (*NO_SHELL_ARGS, "-c", 'web_search="disabled"', *NO_IMAGE_ARGS)
PROMPT_ONLY_PROFILE = "codex_ops_prompt_only"


def _prompt_environment(root, owner_auth, env):
    home, codex = root / "home", root / "codex-home"
    home.mkdir()
    codex.mkdir()
    (codex / "auth.json").symlink_to(owner_auth)
    return dict(env, HOME=str(home), CODEX_HOME=str(codex))


def prompt_only(prompt, schema=None, *, timeout=TIMEOUT, bin="codex", runner=None):
    """A prompt-only call: the model reaches nothing outside `prompt`.

    Returns the parsed answer with a schema (enforced by codex through
    strict_schema(): a property the schema left optional comes back null,
    read as absent), the answer text without one; raises CodexOpsError
    otherwise, a spent allowance as `usage-limit`.

    The call owns the process. It runs an ISOLATED profile that reads and
    writes only an empty working directory of its own, network off, with
    PROMPT_ONLY_ARGS, under a HOME and a CODEX_HOME of its own. That codex
    home holds only the profile and a link to the owner's auth.json, so none
    of the owner's config.toml, AGENTS.md, hooks, rules, MCP servers, skills
    or plugins load. Every directory the call made is removed when it ends,
    whatever the outcome; removal removes the link, not the owner's file. If
    codex refreshed the login during the call (auth.json is no longer the
    link), the refreshed file first replaces the owner's.
    runner is as for run_exec(), for tests.
    """
    return _prompt_call(prompt, schema, timeout=timeout, bin=bin, runner=runner)[0].payload


def prompt_chosen(prompt, *, model, effort):
    """A prompt-only call on a chosen model and effort, at standard speed, that
    also returns what the call's own codex home recorded.

    The Supervisor's try of a role's choice (docs/specs/model-choice.md item
    6). The run is prompt_only()'s, with `-m`, `model_reasoning_effort` and
    CHOICE_ARGS in place of the pin. Returns (Run, rollout): Run.stdout is the
    `--json` stream, and `rollout` is the list of JSON objects of every rollout
    file under that home's `sessions/`, read before the directories are
    removed. Raises CodexOpsError as prompt_only() does.
    """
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
    """prompt_only()'s run: (Run, the rollout lines of its codex home)."""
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
    """Write a login codex refreshed during the call back over the owner's.

    codex refreshes auth.json when its last_refresh is about 8 days old and
    writes the file back (docs); in a call's home that replaces the link
    with a file. The owner's file is replaced atomically, beside itself.
    """
    if call_auth.is_symlink() or not call_auth.is_file():
        return
    target = Path(os.path.realpath(owner_auth))
    tmp = target.with_name(f".{target.name}.codex-ops-{os.getpid()}")
    shutil.copyfile(call_auth, tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)


# ---- reading what a run produced ------------------------------------------

def iter_events(stdout):
    """Each JSON object event of a --json stream, skipping what is not one.

    Lenient, for reading a stream outcome() already judged. LF only: a U+2028
    inside a JSON string must not split an event.
    """
    for line in (stdout or "").split("\n"):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def _strict_events(stdout):
    """The events of stdout, or None when a non-empty line is not JSON."""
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
    """The message of an error value. A refused request nests the API's JSON
    error, pretty-printed, inside the message string (measured 2026-10-03)."""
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
    """Judge a finished codex exec: a Run, or CodexOpsError naming the kind.

    An `error` event fails the run only when no turn.completed follows it: the
    CLI also reports retries on that type. Unknown event types are ignored,
    since the CLI adds them; a line that is not JSON is a protocol failure,
    and so is exit 0 without turn.completed.
    """
    run = Run(code=code, stdout=stdout or "", stderr=stderr or "")
    events = _strict_events(run.stdout)
    if events is None:
        raise CodexOpsError("protocol", "a stdout line is not JSON", run)
    failure, pending, completed = "", "", False
    reports = {}  # the whole failing event, whose code may hold what message omits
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
    # Only codex's own failure reports are read: items quote whatever the task
    # read, so a phrase there says nothing about the run (f-ah-20261026-132650).
    # 0.164.0 reports a missing sign-in as a 401, not "Not logged in" (measured 2026-10-27).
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


# ---- the strict schema -----------------------------------------------------

# Keywords Structured Outputs refuses (allOf measured 2026-10-03; the rest per
# the OpenAI docs). Refused here, before a paid run.
UNSUPPORTED = ("allOf", "not", "if", "then", "else", "dependentRequired",
               "dependentSchemas", "patternProperties")


def strict_schema(schema):
    """A copy of schema in the strict form --output-schema accepts.

    Every object gets `additionalProperties: false` and `required` naming
    every property, at every depth. A property the original left out of
    `required` becomes nullable first, so the model answers null instead of
    inventing a value; the caller reads null as absent. `$defs` and
    `definitions` are walked, so an object reached through `$ref` is
    hardened. A keyword in UNSUPPORTED raises CodexOpsError with its path.
    Never mutates the argument.
    """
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
    """schema widened to also accept null."""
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
