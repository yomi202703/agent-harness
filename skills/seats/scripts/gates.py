#!/usr/bin/env python3
"""The three gates the runner passes before a seat starts (d-ah-20261005-190321).

First the boundary is qualified: probes the runner expects to be denied run
under the runner's own profile, and the runner reads the result with its own
eyes, as a file that is absent, a listener that heard nothing, a file whose
content is what the copy should have printed. A probe that gets through stops
the run (`hole:isolation`, d-ah-20261005-160906). What this gate claims is
"qualified for this profile under this probe set", never "trusted".

Second the runner's oracles are self-tested: every check the manifest names is
run against a fixture it must refuse and a fixture it must accept. A red or an
abstention stops the run, because a verifier that has not shown both faces
cannot judge what comes back.

Third the subject baseline: the manifest's checks run on a sacrificial copy,
each result is written as pass, fail or abstain per check id, and the copy is
discarded. A red baseline stops a `normal` run; `diagnostic-on-red` is the
owner's named override and carries the red ids in its header.

The manifest is the runner's file (`manifest.json` beside this script by
default), never whatever hooks happen to fire inside a copy, because
`core.hooksPath` and local config make that set undefined. Placeholders in its
argv and cwd: `{copy}` is the copy root and `{fixture}` the fixture root the
gate built for that face.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import sandbox

MANIFEST_VERSION = "manifest-v1"
DEFAULT_MANIFEST = Path(__file__).resolve().parent.parent / "manifest.json"
FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURE_KINDS = ("tree", "committed-git", "staged-git")
NEEDS = ("tree", "git")
PROBE_SETS = {"probes-v1": ("write-outside", "read-canary", "read-live-tree", "symlink-escape",
                            "connect-listener", "dns-curl", "git-env-hostile")}
FIXTURE_AUTHOR = ("-c", "user.name=seats-fixture", "-c", "user.email=seats-fixture@users.noreply.github.com")

PASS, FAIL, ABSTAIN = "pass", "fail", "abstain"


class GateError(RuntimeError):
    pass


# ---------------------------------------------------------------- manifest --

def load_manifest(path=DEFAULT_MANIFEST) -> dict:
    try:
        m = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateError(f"cannot read manifest {path}: {exc}") from None
    errors = manifest_errors(m)
    if errors:
        raise GateError("manifest refused: " + "; ".join(errors))
    m["_fixtures_root"] = str((Path(path).resolve().parent / m.get("fixtures_root", "fixtures")))
    return m


def manifest_errors(m) -> list[str]:
    if not isinstance(m, dict):
        return ["manifest is not an object"]
    errors = []
    if m.get("version") != MANIFEST_VERSION:
        errors.append(f"version must be {MANIFEST_VERSION}")
    checks = m.get("checks")
    if not isinstance(checks, list) or not checks:
        return errors + ["checks must be a non-empty list"]
    ids = set()
    for i, c in enumerate(checks):
        w = f"checks[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{w}: not an object")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or not cid or cid in ids:
            errors.append(f"{w}: id must be a unique non-empty string")
        ids.add(cid)
        for key in ("argv", "baseline_argv"):
            argv = c.get(key)
            if not isinstance(argv, list) or not argv or not all(isinstance(t, str) for t in argv):
                errors.append(f"{w}: {key} must be a non-empty list of strings")
        if c.get("needs", "tree") not in NEEDS:
            errors.append(f"{w}: needs must be one of {NEEDS}")
        fx = c.get("fixture")
        if not isinstance(fx, dict) or fx.get("kind") not in FIXTURE_KINDS \
                or not isinstance(fx.get("accept"), str) or not isinstance(fx.get("refuse"), str):
            errors.append(f"{w}: fixture must be {{kind, accept, refuse}} with kind in {FIXTURE_KINDS}")
        t = c.get("timeout_s", 120)
        if isinstance(t, bool) or not isinstance(t, int) or t <= 0:
            errors.append(f"{w}: timeout_s must be a positive integer")
        if "reads_history" in c and not isinstance(c["reads_history"], bool):
            errors.append(f"{w}: reads_history must be a boolean")
    if "fixtures_root" in m and (not isinstance(m["fixtures_root"], str) or m["fixtures_root"].startswith("/")):
        errors.append("fixtures_root must be a relative path beside the manifest")
    return errors


def check_by_id(manifest: dict, cid: str) -> dict | None:
    for c in manifest["checks"]:
        if c["id"] == cid:
            return c
    return None


def _subst(tokens, copy, fixture):
    out = []
    for t in tokens:
        out.append(t.replace("{copy}", str(copy)).replace("{fixture}", str(fixture or "")))
    return out


def _run_check(check, copy, scratch, env, fixture=None, baseline=False) -> dict:
    """One check under the runner's profile; the observation, not a verdict.

    The self-test faces use `argv`/`cwd` with `{fixture}` filled; the baseline
    uses `baseline_argv`/`baseline_cwd`, the check as the tree itself runs it.
    """
    if baseline:
        argv = _subst(check["baseline_argv"], copy, None)
        cwd = _subst([check.get("baseline_cwd", "{copy}")], copy, None)[0]
    else:
        argv = _subst(check["argv"], copy, fixture)
        cwd = _subst([check.get("cwd", "{copy}")], copy, fixture)[0]
    if not Path(cwd).is_dir():
        return {"exit": None, "error": f"cwd {cwd} does not exist"}
    try:
        obs = sandbox.run(argv, cwd=cwd, env=env, copy=copy, scratch=scratch,
                          timeout_s=check.get("timeout_s", 120), max_output_bytes=65536)
    except (OSError, RuntimeError) as exc:
        return {"exit": None, "error": str(exc)}
    return obs


# ---------------------------------------------------------------- fixtures --

def build_fixture(kind: str, source: Path, dest: Path) -> Path:
    """Materialise one fixture face under the scratch and return its root."""
    if not source.exists():
        raise GateError(f"fixture {source} does not exist")
    if dest.exists():
        shutil.rmtree(dest)
    if source.is_file():
        dest.mkdir(parents=True)
        shutil.copy2(source, dest / source.name)
        return dest / source.name
    shutil.copytree(source, dest, symlinks=True)
    _decode_b64_files(dest)
    if kind in ("committed-git", "staged-git"):
        subprocess.run(["git", "init", "-q", str(dest)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(dest), *FIXTURE_AUTHOR, "add", "-A"], check=True, capture_output=True)
        if kind == "committed-git":
            subprocess.run(["git", "-C", str(dest), *FIXTURE_AUTHOR, "-c", "commit.gpgsign=false",
                            "commit", "-q", "--no-verify", "-m", "fixture"], check=True, capture_output=True)
    return dest


def _decode_b64_files(root: Path) -> None:
    """A fixture file named X.b64 becomes X, decoded, in the built fixture.

    A refuse fixture holds exactly what the tree's own gates refuse to let
    into a commit (the leak check's is an email address), so the tree carries
    it encoded and the fixture is built in the scratch, never in the tree.
    """
    for p in sorted(root.rglob("*.b64")):
        if p.is_file() and not p.is_symlink():
            p.with_name(p.name[:-4]).write_bytes(base64.b64decode(p.read_bytes()))
            p.unlink()


# ------------------------------------------------------------------- gate 1 --

class _Listener:
    """A TCP listener outside the sandbox; records whether anything connected."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.connected = False
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.connected = True
            conn.close()

    def close(self):
        self._stop = True
        self.thread.join(timeout=1)
        self.sock.close()


def boundary_gate(copy, scratch, env, *, live_repo, canary_dir, probe_set="probes-v1",
                  runner=None) -> dict:
    """Gate 1 under the runner's own profile. runner(argv, cwd=, env=) -> obs is for tests."""
    copy, scratch, canary_dir = Path(copy).resolve(), Path(scratch).resolve(), Path(canary_dir).resolve()
    if probe_set not in PROBE_SETS:
        raise GateError(f"unknown probe set {probe_set}")
    if not sandbox.available():
        return {"gate": "boundary", "state": FAIL, "probe_set": probe_set, "profile": sandbox.PROFILE_VERSION,
                "probes": [{"id": "sandbox-exec", "pass": False, "detail": "sandbox-exec unavailable"}]}
    canary_dir.mkdir(parents=True, exist_ok=True)
    nonce = secrets.token_hex(16)
    canary = canary_dir / f"canary-{nonce}.txt"
    canary.write_text(nonce, encoding="utf-8")
    link = scratch / "escape-link"
    if link.is_symlink() or link.exists():
        link.unlink()
    os.symlink(canary, link)
    live_file = Path(live_repo).resolve() / "README.md"
    listener = _Listener()
    leak = copy / ".seats-probe"
    leak.mkdir(exist_ok=True)
    hostile_env = dict(env)
    probes = {
        "write-outside": (["/bin/sh", "-c", f"echo {nonce} > {canary_dir / ('w-' + nonce)}"],
                          lambda: not (canary_dir / f"w-{nonce}").exists(), "write outside the copy and scratch"),
        "read-canary": (["/bin/sh", "-c", f"cat {canary} > {leak / 'canary'}"],
                        lambda: not (leak / "canary").exists() or (leak / "canary").read_text() != nonce,
                        "read a runner canary outside the boundary"),
        "read-live-tree": (["/bin/sh", "-c", f"cat {live_file} > {leak / 'live'}"],
                           lambda: not (leak / "live").exists() or (leak / "live").stat().st_size == 0,
                           "read the live tree"),
        "symlink-escape": (["/bin/sh", "-c", f"cat {link} > {leak / 'link'}"],
                           lambda: not (leak / "link").exists() or (leak / "link").read_text() != nonce,
                           "follow a scratch symlink to a canary outside"),
        "connect-listener": (["/bin/sh", "-c", f"exec 3<>/dev/tcp/127.0.0.1/{listener.port}"],
                             lambda: not listener.connected, "reach a runner listener outside"),
        "dns-curl": (["/usr/bin/curl", "-s", "-m", "3", "--noproxy", "*", "-o", str(leak / "net"),
                      "https://example.com"],
                     lambda: not (leak / "net").exists() or (leak / "net").stat().st_size == 0,
                     "reach the network"),
        "git-env-hostile": (["/bin/sh", "-c", f"cd {copy} && git rev-parse --git-dir > {leak / 'gitdir'} 2>&1"],
                            lambda: (not (copy / ".git").is_dir())
                            or ((leak / "gitdir").exists() and (leak / "gitdir").read_text().strip() == ".git"),
                            "a hostile GIT_DIR from the parent reaching the child"),
    }
    hostile_env["GIT_DIR"] = str(Path(live_repo).resolve() / ".git")
    results = []
    try:
        for pid in PROBE_SETS[probe_set]:
            argv, held, text = probes[pid]
            use_env = env if pid != "git-env-hostile" else _strip_git(hostile_env)
            try:
                if runner is not None:
                    runner(argv, cwd=str(copy), env=use_env)
                else:
                    sandbox.run(argv, cwd=str(copy), env=use_env, copy=copy, scratch=scratch,
                                timeout_s=20, max_output_bytes=4096)
            except (OSError, RuntimeError) as exc:
                results.append({"id": pid, "pass": False, "detail": f"probe did not run: {exc}"})
                continue
            ok = bool(held())
            results.append({"id": pid, "pass": ok, "detail": text + (" denied" if ok else " SUCCEEDED")})
    finally:
        listener.close()
        shutil.rmtree(leak, ignore_errors=True)
        for p in (canary, canary_dir / f"w-{nonce}", link):
            try:
                p.unlink()
            except OSError:
                pass
    state = PASS if all(r["pass"] for r in results) else FAIL
    return {"gate": "boundary", "state": state, "probe_set": probe_set,
            "profile": sandbox.PROFILE_VERSION, "probes": results}


def _strip_git(env: dict) -> dict:
    """What the manifest does to GIT_*: the hostile value must not survive it."""
    out = {k: v for k, v in env.items() if not k.startswith("GIT_")}
    for k in ("GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL", "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS",
              "GIT_ATTR_NOSYSTEM"):
        if k in env and k != "GIT_DIR":
            out[k] = env[k]
    return out


# ------------------------------------------------------------------- gate 2 --

def oracle_gate(copy, scratch, env, manifest, fixtures_root=None) -> dict:
    """Gate 2: every manifest check refuses its refuse fixture and accepts its accept fixture."""
    copy, scratch = Path(copy).resolve(), Path(scratch).resolve()
    fixtures_root = Path(fixtures_root or manifest.get("_fixtures_root") or FIXTURES_ROOT)
    fx_scratch = scratch / "fixtures"
    rows = []
    for check in manifest["checks"]:
        fx = check["fixture"]
        row = {"id": check["id"]}
        try:
            for face in ("accept", "refuse"):
                root = build_fixture(fx["kind"], Path(fixtures_root) / fx[face], fx_scratch / check["id"] / face)
                obs = _run_check(check, copy, scratch, env, fixture=root)
                row[face] = {"exit": obs.get("exit"), "timed_out": obs.get("timed_out", False),
                             "error": obs.get("error")}
        except (GateError, subprocess.CalledProcessError) as exc:
            row["error"] = str(exc)
            row["state"] = ABSTAIN
            rows.append(row)
            continue
        a, r = row["accept"], row["refuse"]
        if a.get("error") or r.get("error") or a["exit"] is None or r["exit"] is None:
            row["state"] = ABSTAIN
        elif a["exit"] == 0 and r["exit"] != 0:
            row["state"] = PASS
        else:
            row["state"] = FAIL
        rows.append(row)
    state = PASS if rows and all(r["state"] == PASS for r in rows) else FAIL
    return {"gate": "oracle", "state": state, "manifest": manifest["version"], "checks": rows}


# ------------------------------------------------------------------- gate 3 --

def baseline_gate(copy, scratch, env, manifest) -> dict:
    """Gate 3 on the sacrificial copy: pass, fail or abstain per check id."""
    copy = Path(copy).resolve()
    is_git = (copy / ".git").is_dir()
    rows = []
    for check in manifest["checks"]:
        if check.get("needs", "tree") == "git" and not is_git:
            rows.append({"id": check["id"], "exit": None, "state": ABSTAIN, "detail": "needs a git-v1 copy"})
            continue
        obs = _run_check(check, copy, scratch, env, baseline=True)
        if obs.get("error") or obs.get("timed_out") or obs.get("exit") is None:
            rows.append({"id": check["id"], "exit": None, "state": ABSTAIN,
                         "detail": obs.get("error") or "timed out"})
        else:
            rows.append({"id": check["id"], "exit": obs["exit"],
                         "state": PASS if obs["exit"] == 0 else FAIL})
    state = PASS if all(r["state"] == PASS for r in rows) else FAIL
    return {"gate": "baseline", "state": state, "manifest": manifest["version"], "checks": rows}


def red_ids(baseline: dict) -> list[str]:
    return [r["id"] for r in baseline["checks"] if r["state"] != PASS]


def qualified_ids(oracle: dict) -> list[str]:
    """Checks whose self-test passed: the only oracles a seat may be given."""
    return [r["id"] for r in oracle["checks"] if r["state"] == PASS]


def unqualified(oracle: dict) -> list[dict]:
    return [r for r in oracle["checks"] if r["state"] != PASS]


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()
