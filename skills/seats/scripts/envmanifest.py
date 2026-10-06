#!/usr/bin/env python3
"""The environment a seat's shell and a replay run in: constructed, not inherited
(d-ah-20261006-110728).

The rule is "environment equals this manifest". Nothing of the runner's own
environment passes through. The manifest gives a disposable HOME, a
scratch-backed TMPDIR and XDG roots, a fixed locale and timezone, a
runner-owned PATH of approved toolchain directories that never includes the
copy or the scratch, bytecode written into the scratch, every GIT_* stripped
with only runner values added, and no system or global git config. A caller
may add key=value pairs, but not one from the FORBIDDEN families: the
variables that redefine an interpreter, a shell or git, agent sockets, proxies
and credentials.

`MANIFEST_VERSION` is what the run header names, and `digest()` is the hash
of the exact environment a process received, so two runs can be told apart by
their environment and not only by their revision.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
from pathlib import Path

MANIFEST_VERSION = "env-v1"

# Real binaries, not /usr/bin shims: the shims call xcrun, which writes a
# cache under the per-user temp directory, and the strict profile denies that.
TOOLCHAIN = (
    "/opt/homebrew/bin",
    "/Library/Developer/CommandLineTools/usr/bin",
    "/usr/bin",
    "/bin",
    "/usr/sbin",
    "/sbin",
)

FORBIDDEN = (
    "GIT_*", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "BASH_ENV", "ENV",
    "ZDOTDIR", "CDPATH", "NODE_OPTIONS", "NODE_PATH", "RUBYOPT", "RUBYLIB", "PERL5LIB",
    "PERL5OPT", "DYLD_*", "LD_*", "SSH_AUTH_SOCK", "SSH_AGENT_PID", "GPG_AGENT_INFO",
    "*_PROXY", "*_proxy", "AWS_*", "*TOKEN*", "*SECRET*", "*_KEY", "*API_KEY*", "*PASSWORD*",
    "CODEX_*", "CLAUDE_*", "ANTHROPIC_*", "OPENAI_*",
    # set by the manifest itself; an addition may not redefine them
    "HOME", "PATH", "TMPDIR", "TMP", "TEMP", "XDG_*", "LANG", "LC_*", "TZ",
    "PYTHONPYCACHEPREFIX", "SEATS_*",
)


class EnvError(ValueError):
    pass


def forbidden(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pat) for pat in FORBIDDEN)


def build(scratch, *, copy, toolchain=TOOLCHAIN, extra=None, timezone="UTC",
          locale="C.UTF-8") -> dict:
    """The environment dict. Creates the scratch subdirectories it names."""
    scratch, copy = Path(scratch).resolve(), Path(copy).resolve()
    for d in toolchain:
        dp = Path(d).resolve()
        if dp == copy or copy in dp.parents or dp == scratch or scratch in dp.parents:
            raise EnvError(f"toolchain directory {d} lies inside the copy or the scratch")
    home = scratch / "home"
    tmp = scratch / "tmp"
    xdg = scratch / "xdg"
    pycache = scratch / "pycache"
    for d in (home, tmp, xdg / "cache", xdg / "config", xdg / "state", xdg / "data", pycache):
        d.mkdir(parents=True, exist_ok=True)
    env = {
        "HOME": str(home),
        "TMPDIR": str(tmp),
        "XDG_CACHE_HOME": str(xdg / "cache"),
        "XDG_CONFIG_HOME": str(xdg / "config"),
        "XDG_STATE_HOME": str(xdg / "state"),
        "XDG_DATA_HOME": str(xdg / "data"),
        "PATH": ":".join(toolchain),
        "LANG": locale,
        "LC_ALL": locale,
        "TZ": timezone,
        "PYTHONPYCACHEPREFIX": str(pycache),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONSAFEPATH": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_ATTR_NOSYSTEM": "1",
        "SEATS_ENV_MANIFEST": MANIFEST_VERSION,
        "TERM": "dumb",
    }
    for key, value in (extra or {}).items():
        if not isinstance(key, str) or not key or not isinstance(value, str):
            raise EnvError(f"environment addition {key!r} must be a string key with a string value")
        if forbidden(key):
            raise EnvError(f"environment addition {key!r} is in a forbidden family")
        env[key] = value
    return env


def canonical(env: dict) -> dict:
    """The environment with its scratch paths replaced by the token {scratch}.

    Two environments built from the same manifest at two scratch paths are the
    same environment; the digest must say so, or every replay carries a new
    identity and the header stops naming anything.
    """
    home = env.get("HOME")
    scratch = str(Path(home).parent) if home else None
    out = {}
    for k, v in env.items():
        if scratch and isinstance(v, str) and (v == scratch or v.startswith(scratch + "/")):
            v = "{scratch}" + v[len(scratch):]
        out[k] = v
    return out


def digest(env: dict) -> str:
    """sha256 over the sorted canonical key=value lines; the header's environment identity."""
    c = canonical(env)
    body = "\n".join(f"{k}={c[k]}" for k in sorted(c)).encode()
    return hashlib.sha256(body).hexdigest()


def main(argv=None) -> int:
    import argparse
    import sys
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--copy", required=True)
    a = ap.parse_args(argv)
    try:
        env = build(a.scratch, copy=a.copy)
    except EnvError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("NEXT: the toolchain is the manifest's; move the copy or the scratch out of it",
              file=sys.stderr)
        return 1
    print(json.dumps({"version": MANIFEST_VERSION, "digest": digest(env), "env": env}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
