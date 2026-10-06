#!/usr/bin/env python3
"""A recipe has two halves, and only one is the seat's (d-ah-20261006-110728).

The stimulus is the seat's: a working directory relative to the copy root, the
executable's identity and a literal argv, stdin bytes, the declared state the
copy must be in (six verbs), a seed where randomness is controllable, and
explicit additions to the environment profile. The envelope is the runner's:
object id, copy profile, environment manifest, toolchain, timeout, output cap,
termination semantics, the repetition policy, the files to observe and the
oracle kind. The seat may *request* a repetition count and *suggest* files to
observe; the runner resolves both into the envelope before any replay outcome
is seen (d-ah-20261006-111358).

The replay process is a subject-owned executable invoked directly, or an
interpreter from a short list given a subject-owned script as its first
argument. Anything that lets the seat decide the outcome inside the stimulus
is refused as `malformed:oracle_in_stimulus`: a shell wrapper, an interpreter
`-c` or `-m`, a pipeline or redirection token, grep, diff or test, a retry or
timing word, an expected exit, hash or pass/fail field, an executable the
declared state itself wrote. A seat that writes `target | grep bad; exit $?`
has handed the runner its own verdict as an exit status.

State is applied by the runner with six verbs and nothing else: write, delete,
chmod_exec, symlink, stage, unstage. A free "run these setup commands" field
does not exist.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
from pathlib import Path

import envmanifest

STIMULUS_FIELDS = frozenset({"cwd", "executable", "argv", "stdin_b64", "state", "seed", "env",
                             "repeat_request", "observe_files", "note"})
STIMULUS_REQUIRED = ("executable", "argv")

ENVELOPE_FIELDS = ("object_id", "copy_profile", "env_manifest", "env_digest", "toolchain",
                   "timeout_s", "max_output_bytes", "termination", "repetition", "observe_files",
                   "oracle_kind")

VERBS = ("write", "delete", "chmod_exec", "symlink", "stage", "unstage")
GIT_VERBS = ("stage", "unstage")

INTERPRETERS = frozenset({"python3", "sh", "bash"})
FORBIDDEN_TOKENS = frozenset({
    "|", "||", "&&", ";", ">", ">>", "<", "<<", "2>", "2>&1", "&", "`", "$(", "$?",
    "-c", "-m", "-e", "--eval", "eval", "exec", "exit", "grep", "egrep", "fgrep", "rg", "diff",
    "cmp", "test", "[", "[[", "sleep", "timeout", "time", "watch", "until", "while", "for",
    "xargs", "env", "nohup", "sudo", "expect",
})
FORBIDDEN_SUBSTRINGS = ("$(", "`", "expect_", "assert", "should_")
FORBIDDEN_FIELD_WORDS = ("expect", "exit_code", "expected", "hash", "pass", "fail", "verdict",
                         "threshold", "timeout", "retry")

MAX_STATE_BYTES = 4 * 1024 * 1024
MAX_REPEAT = 9
DEFAULT_TIMEOUT_S = 120
DEFAULT_MAX_OUTPUT = 1 << 20

ORACLE_IN_STIMULUS = "malformed:oracle_in_stimulus"
MALFORMED = "malformed:stimulus"


class RecipeError(ValueError):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


def _rel_ok(rel) -> bool:
    if not isinstance(rel, str) or not rel or rel.startswith("/") or rel.startswith("~"):
        return False
    parts = Path(rel).parts
    return bool(parts) and ".." not in parts and "\0" not in rel


def state_errors(state) -> list[str]:
    if state is None:
        return []
    if not isinstance(state, list):
        return ["state must be a list of verb objects"]
    errors = []
    total = 0
    for i, op in enumerate(state):
        where = f"state[{i}]"
        if not isinstance(op, dict) or "verb" not in op:
            errors.append(f"{where}: not a verb object")
            continue
        verb = op["verb"]
        if verb not in VERBS:
            errors.append(f"{where}: verb must be one of {', '.join(VERBS)}; got {verb!r}")
            continue
        if verb in ("write", "delete", "chmod_exec", "symlink"):
            if not _rel_ok(op.get("path")):
                errors.append(f"{where}: path must be relative and inside the copy")
            extra = set(op) - {"verb", "path", "content_b64", "target"}
            if extra:
                errors.append(f"{where}: fields {sorted(extra)} are not the verb's")
        if verb == "write":
            try:
                total += len(base64.b64decode(op.get("content_b64", ""), validate=True))
            except (ValueError, TypeError):
                errors.append(f"{where}: content_b64 is not base64")
        elif verb == "symlink":
            target = op.get("target")
            if not isinstance(target, str) or not target or target.startswith("/"):
                errors.append(f"{where}: symlink target must be a relative path")
            elif op.get("path") and _rel_ok(op["path"]):
                joined = os.path.normpath(os.path.join(os.path.dirname(op["path"]), target))
                if joined.startswith(".."):
                    errors.append(f"{where}: symlink target leaves the copy")
        elif verb in GIT_VERBS:
            paths = op.get("paths")
            if not isinstance(paths, list) or not paths or not all(_rel_ok(p) for p in paths):
                errors.append(f"{where}: paths must be a non-empty list of relative paths")
            extra = set(op) - {"verb", "paths"}
            if extra:
                errors.append(f"{where}: fields {sorted(extra)} are not the verb's")
    if total > MAX_STATE_BYTES:
        errors.append(f"state writes {total} bytes, over the cap {MAX_STATE_BYTES}")
    return errors


def state_written_paths(state) -> set[str]:
    return {op["path"] for op in (state or []) if isinstance(op, dict) and op.get("verb") in ("write", "symlink", "chmod_exec") and isinstance(op.get("path"), str)}


def oracle_errors(stim: dict) -> list[str]:
    """Why the stimulus carries its own verdict. Empty means it does not."""
    errors = []
    exe = stim.get("executable")
    argv = stim.get("argv") or []
    if isinstance(exe, str):
        base = os.path.basename(exe)
        if base in INTERPRETERS:
            if not argv or not _rel_ok(argv[0]):
                errors.append(f"interpreter {base} must be given a subject-owned script path as argv[0]")
        elif base in FORBIDDEN_TOKENS or base in {"zsh", "dash", "ksh", "fish", "perl", "ruby",
                                                  "node", "python", "osascript", "expect"}:
            errors.append(f"executable {exe!r} is a shell, wrapper or interpreter outside the"
                          " allowed list")
        elif not _rel_ok(exe):
            errors.append("executable must be a relative path inside the copy, or one of"
                          f" {sorted(INTERPRETERS)}")
        if _rel_ok(exe) and exe in state_written_paths(stim.get("state")):
            errors.append(f"executable {exe!r} is written by the declared state; a seat-authored"
                          " executable is an oracle in disguise")
    if isinstance(argv, list):
        for tok in argv:
            if not isinstance(tok, str):
                continue
            if tok in FORBIDDEN_TOKENS or any(s in tok for s in FORBIDDEN_SUBSTRINGS):
                errors.append(f"argv token {tok!r} is a shell, judgement or timing word")
        if argv and isinstance(exe, str) and os.path.basename(exe) in INTERPRETERS:
            if argv[0] in state_written_paths(stim.get("state")):
                errors.append(f"script {argv[0]!r} is written by the declared state")
    for key in stim:
        low = key.lower()
        if any(w in low for w in FORBIDDEN_FIELD_WORDS):
            errors.append(f"field {key!r} names an expectation; the oracle is the runner's")
    note = stim.get("note")
    if isinstance(note, str) and any(s in note for s in FORBIDDEN_SUBSTRINGS):
        errors.append("note carries a judgement word; say what to run, not what should happen")
    return errors


def validate_stimulus(stim, tree_paths: set[str] | None = None) -> None:
    """Raise RecipeError(status, message) unless stim is a stimulus the runner can replay."""
    if not isinstance(stim, dict):
        raise RecipeError(MALFORMED, "stimulus is not an object")
    problems = []
    extra = set(stim) - STIMULUS_FIELDS
    oracle = oracle_errors(stim)
    if oracle:
        raise RecipeError(ORACLE_IN_STIMULUS, "; ".join(oracle))
    if extra:
        problems.append(f"fields {sorted(extra)} are not the stimulus's")
    for name in STIMULUS_REQUIRED:
        if name not in stim:
            problems.append(f"missing {name}")
    argv = stim.get("argv")
    if not isinstance(argv, list) or not all(isinstance(t, str) for t in argv):
        problems.append("argv must be a list of strings")
    cwd = stim.get("cwd", ".")
    if cwd != "." and not _rel_ok(cwd):
        problems.append("cwd must be '.' or a relative path inside the copy")
    if "stdin_b64" in stim:
        try:
            base64.b64decode(stim["stdin_b64"], validate=True)
        except (ValueError, TypeError):
            problems.append("stdin_b64 is not base64")
    problems.extend(state_errors(stim.get("state")))
    seed = stim.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        problems.append("seed must be an integer")
    env = stim.get("env")
    if env is not None:
        if not isinstance(env, dict):
            problems.append("env must be an object of string additions")
        else:
            for k, v in env.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    problems.append(f"env {k!r} must map a string to a string")
                elif envmanifest.forbidden(k):
                    problems.append(f"env {k!r} is in a forbidden family")
    rr = stim.get("repeat_request")
    if rr is not None and (isinstance(rr, bool) or not isinstance(rr, int) or rr < 1 or rr > MAX_REPEAT):
        problems.append(f"repeat_request must be an integer from 1 to {MAX_REPEAT}")
    obs = stim.get("observe_files")
    if obs is not None and (not isinstance(obs, list) or not all(_rel_ok(p) for p in obs)):
        problems.append("observe_files must be a list of relative paths")
    note = stim.get("note")
    if note is not None and (not isinstance(note, str) or len(note) > 400):
        problems.append("note must be a string of at most 400 characters")
    exe = stim.get("executable")
    is_interp = isinstance(exe, str) and "/" not in exe and exe in INTERPRETERS
    if isinstance(exe, str) and not is_interp and not _rel_ok(exe):
        problems.append("executable must be an interpreter name or a relative path inside the copy")
    if tree_paths is not None and isinstance(exe, str) and not is_interp and _rel_ok(exe) and exe not in tree_paths:
        problems.append(f"executable {exe!r} is not a path of the tree at this object id")
    if tree_paths is not None and isinstance(exe, str) and os.path.basename(exe) in INTERPRETERS \
            and isinstance(argv, list) and argv and isinstance(argv[0], str) and argv[0] not in tree_paths:
        problems.append(f"script {argv[0]!r} is not a path of the tree at this object id")
    if problems:
        raise RecipeError(MALFORMED, "; ".join(problems))


def stimulus_digest(stim: dict) -> str:
    return hashlib.sha256(json.dumps(stim, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def apply_state(copy, state, *, git: bool) -> str:
    """Apply the six verbs to the copy and return the sha256 of the applied state.

    `git` says whether the copy is git-v1; stage and unstage are refused on a
    tree-v1 copy. Every path is joined under the copy root and checked again.
    """
    copy = Path(copy).resolve()
    errors = state_errors(state)
    if errors:
        raise RecipeError(MALFORMED, "; ".join(errors))
    for op in state or []:
        verb = op["verb"]
        if verb in GIT_VERBS:
            if not git:
                raise RecipeError(MALFORMED, f"verb {verb} needs a git-v1 copy")
            args = ["add", "--"] if verb == "stage" else ["reset", "-q", "--"]
            proc = subprocess.run(["git", "-C", str(copy), *args, *op["paths"]],
                                  capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                raise RecipeError(MALFORMED, f"{verb} failed: {proc.stderr.strip()}")
            continue
        target = copy.joinpath(*Path(op["path"]).parts)
        if verb == "write":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64.b64decode(op.get("content_b64", "")))
        elif verb == "delete":
            if target.is_dir() and not target.is_symlink():
                raise RecipeError(MALFORMED, f"delete {op['path']!r} names a directory")
            if target.exists() or target.is_symlink():
                target.unlink()
        elif verb == "chmod_exec":
            os.chmod(target, (target.stat().st_mode | 0o111) & 0o7777)
        elif verb == "symlink":
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                target.unlink()
            os.symlink(op["target"], target)
    return hashlib.sha256(json.dumps(state or [], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def resolve_envelope(stim: dict, *, object_id: str, copy_profile: str, env: dict, oracle_kind: str,
                     timeout_s: int = DEFAULT_TIMEOUT_S, max_output_bytes: int = DEFAULT_MAX_OUTPUT,
                     repeat_ceiling: int = MAX_REPEAT) -> dict:
    """The runner's half, fixed before the first replay.

    n is 1 unless the stimulus names a source of nondeterminism and asks for
    more (repeat_request with a seed absent); k is n for n <= 2, else n - 1.
    """
    n = 1
    rr = stim.get("repeat_request")
    if isinstance(rr, int) and rr > 1 and stim.get("seed") is None:
        n = min(rr, repeat_ceiling)
    k = n if n <= 2 else n - 1
    return {
        "object_id": object_id,
        "copy_profile": copy_profile,
        "env_manifest": envmanifest.MANIFEST_VERSION,
        "env_digest": envmanifest.digest(env),
        "toolchain": list(envmanifest.TOOLCHAIN),
        "timeout_s": int(timeout_s),
        "max_output_bytes": int(max_output_bytes),
        "termination": "SIGKILL at timeout_s; the observation is then `hang`",
        "repetition": {"n": n, "k": k},
        "observe_files": list(stim.get("observe_files") or []),
        "oracle_kind": oracle_kind,
    }
