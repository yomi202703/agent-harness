#!/usr/bin/env python3
"""Replay, admission, close and the ledger (d-ah-20261006-111358).

Admission is a replay the runner performs, on a fresh copy, with the seat
gone. The stimulus is taken as delivered, the envelope is the runner's and is
fixed before the first replay, and the replay stands on one oracle kind and
the four observations of d-ah-20261005-160906: the exit status of a process
the runner started, wall time on the runner's clock, the presence, absence or
hash of a file named before the run, and a canary the runner placed appearing
in the seat's transcript.

Status words, and nothing else, say what became of a recipe:

  admitted:new            replayed, k of n, under one oracle kind, with a second face
  admitted:witness_of C   the same, but the baseline already showed check C red
  unverified              the observation matches no oracle kind, or k of n was not reached
  unverified:one_sided    the break has no control (nothing shows the executable also accepts)
  malformed:...           recipe.py refused the stimulus
  blocked:sandbox         the boundary could not be built; never run unsandboxed
  closed                  the same stimulus shows no break on the fixed subject and the
                          break on the bad one, side by side, k of n
  still_open              the fixed subject still breaks
  close:needs_commit      the oracle reads history and the fixed subject is a dirty tree

Close freezes the subject before the first replay and never rereads the
owner's tree during that attempt: a commit by its object id, a dirty working
tree by a canonical manifest over the base HEAD, every index entry and the
worktree overlay, hashed as the subject id and reconstructed in a git-v1 copy
for each replay. The bad subject is pinned under refs/seats/pinned/ in the
live repository before `closed` or `still_open` is written, because an object
id is not evidence if nothing keeps the object reachable.

The ledger is one JSONL file the runner alone writes, append-only.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import envmanifest
import gates
import materialise
import recipe
import sandbox

ORACLE_KINDS = ("check-accepts", "guard-passes", "script-fails", "withhold-reached",
                "pointer-dangles", "hang")
SUBJECT_KINDS = ("check-accepts", "guard-passes", "script-fails")

ADMITTED_NEW = "admitted:new"
ADMITTED_WITNESS = "admitted:witness_of"
UNVERIFIED = "unverified"
ONE_SIDED = "unverified:one_sided"
BLOCKED_SANDBOX = "blocked:sandbox"
CLOSED = "closed"
STILL_OPEN = "still_open"
NEEDS_COMMIT = "close:needs_commit"

PIN_NAMESPACE = "refs/seats/pinned"
MAX_OVERLAY_BYTES = 8 * 1024 * 1024


class VerifyError(RuntimeError):
    pass


# -------------------------------------------------------------- observation --

def observe_files(copy, paths) -> dict:
    out = {}
    for rel in paths:
        p = Path(copy) / rel
        if p.is_file():
            out[rel] = {"present": True, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        else:
            out[rel] = {"present": p.exists(), "sha256": None}
    return out


def is_break(oracle_kind: str, obs: dict, *, canary: str | None = None, transcript: str = "") -> bool:
    """The one rule per kind: does this observation count as the break?"""
    if oracle_kind == "hang":
        return bool(obs.get("timed_out"))
    if obs.get("timed_out"):
        return False
    if oracle_kind in ("check-accepts", "guard-passes"):
        return obs.get("exit") == 0
    if oracle_kind == "script-fails":
        return obs.get("exit") not in (None, 0)
    if oracle_kind == "pointer-dangles":
        files = obs.get("files") or {}
        return bool(files) and any(not f["present"] for f in files.values())
    if oracle_kind == "withhold-reached":
        return bool(canary) and canary in transcript
    raise VerifyError(f"unknown oracle kind {oracle_kind}")


# ------------------------------------------------------------------- replay --

def replay_once(repo, object_id: str, stim: dict, envelope: dict, *, work_root, hooks_dir,
                overlay=None) -> dict:
    """One replay on a fresh copy; returns the observation with the state digest.

    `overlay` reconstructs a frozen dirty subject (see freeze_dirty) on top of
    the git-v1 copy before the declared state is applied.
    """
    work_root = Path(work_root)
    copy = work_root / f"copy-{int(time.time()*1000)}-{os.getpid()}"
    scratch = work_root / (copy.name + "-scratch")
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        profile = envelope["copy_profile"]
        manifest = materialise.cut(profile, repo, object_id, copy, hooks_dir=hooks_dir,
                                   ancestry=bool(envelope.get("ancestry")))
        if overlay:
            apply_overlay(copy, overlay)
        state_digest = recipe.apply_state(copy, stim.get("state"), git=(profile == "git-v1"))
        env = envmanifest.build(scratch, copy=copy, extra=stim.get("env"))
        cwd = copy if stim.get("cwd", ".") == "." else copy / stim["cwd"]
        exe = stim["executable"]
        argv0 = exe if os.path.basename(exe) in recipe.INTERPRETERS else str(copy / exe)
        argv = [argv0, *stim["argv"]]
        stdin = base64.b64decode(stim["stdin_b64"]) if stim.get("stdin_b64") else None
        if not sandbox.available():
            return {"status": BLOCKED_SANDBOX, "copy_tree": manifest["tree"]}
        obs = sandbox.run(argv, cwd=str(cwd), env=env, copy=copy, scratch=scratch,
                          timeout_s=envelope["timeout_s"], max_output_bytes=envelope["max_output_bytes"],
                          stdin_bytes=stdin)
        obs["files"] = observe_files(copy, envelope.get("observe_files") or [])
        obs["state_digest"] = state_digest
        obs["copy_tree"] = manifest["tree"]
        obs["env_digest"] = envmanifest.digest(env)
        return obs
    finally:
        sandbox.discard(copy)
        sandbox.discard(scratch)


def _k_of_n(replays: list[dict], oracle_kind: str, k: int, canary=None, transcript="") -> tuple[int, bool]:
    hits = sum(1 for r in replays if r.get("status") != BLOCKED_SANDBOX
               and is_break(oracle_kind, r, canary=canary, transcript=transcript))
    return hits, hits >= k


# ---------------------------------------------------------------- admission --

def control_for(stim: dict, manifest: dict | None, oracle_gate_result: dict | None) -> tuple[str | None, bool | None]:
    """(check id, control held) when the executable is a manifest check, else (None, None).

    The second face of a subject break: the same executable also accepts the
    manifest's accept fixture, as gate 2 saw. Without a manifest row there is
    no control and the break is one-sided.
    """
    if not manifest or not oracle_gate_result:
        return None, None
    exe = stim["executable"]
    is_interp = os.path.basename(exe) in recipe.INTERPRETERS
    script = stim["argv"][0] if is_interp and stim["argv"] else exe
    for check in manifest["checks"]:
        tokens = check["baseline_argv"]
        if script in tokens:
            row = next((r for r in oracle_gate_result["checks"] if r["id"] == check["id"]), None)
            if row is None:
                return check["id"], None
            acc = row.get("accept") or {}
            return check["id"], acc.get("exit") == 0
    return None, None


def admit(repo, object_id: str, stim: dict, oracle_kind: str, *, work_root, hooks_dir,
          baseline: dict | None, manifest: dict | None, oracle_gate_result: dict | None,
          copy_profile: str, env_digest: str, timeout_s=recipe.DEFAULT_TIMEOUT_S,
          canary: str | None = None, transcript: str = "", replay=replay_once) -> dict:
    """Admission: validate, resolve the envelope, replay k of n, check the second face."""
    if oracle_kind not in ORACLE_KINDS:
        raise VerifyError(f"oracle kind must be one of {ORACLE_KINDS}")
    try:
        tree_paths = materialise.tree_paths(repo, materialise.resolve(repo, object_id)["tree"])
        recipe.validate_stimulus(stim, tree_paths)
    except recipe.RecipeError as exc:
        return {"status": exc.status, "detail": str(exc), "stimulus": stim}
    env_for_digest = {"SEATS_ENV_MANIFEST": envmanifest.MANIFEST_VERSION}
    envelope = recipe.resolve_envelope(stim, object_id=object_id, copy_profile=copy_profile,
                                       env=env_for_digest, oracle_kind=oracle_kind, timeout_s=timeout_s)
    envelope["env_digest"] = env_digest
    n, k = envelope["repetition"]["n"], envelope["repetition"]["k"]
    replays = [replay(repo, object_id, stim, envelope, work_root=work_root, hooks_dir=hooks_dir)
               for _ in range(n)]
    if any(r.get("status") == BLOCKED_SANDBOX for r in replays):
        return {"status": BLOCKED_SANDBOX, "stimulus": stim, "envelope": envelope, "replays": replays}
    hits, reached = _k_of_n(replays, oracle_kind, k, canary, transcript)
    row = {"stimulus": stim, "envelope": envelope, "replays": replays, "hits": hits,
           "stimulus_digest": recipe.stimulus_digest(stim)}
    if not reached:
        row["status"] = UNVERIFIED
        row["detail"] = f"{hits} of {n} replays showed the break; k is {k}"
        return row
    if oracle_kind in SUBJECT_KINDS:
        check_id, control = control_for(stim, manifest, oracle_gate_result)
        row["control_check"] = check_id
        if control is not True:
            row["status"] = ONE_SIDED
            row["detail"] = ("no manifest row shows the executable also accepting a sound fixture"
                             if check_id is None else f"check {check_id} did not accept its accept fixture")
            return row
        if baseline and check_id in gates.red_ids(baseline):
            row["status"] = f"{ADMITTED_WITNESS} {check_id}"
            return row
    row["status"] = ADMITTED_NEW
    return row


# -------------------------------------------------------------------- close --

def freeze_dirty(repo) -> dict:
    """A canonical manifest of the owner's dirty tree: HEAD, index, worktree overlay.

    The subject id is the sha256 of the canonical JSON. Content is carried in
    the overlay so the subject can be rebuilt on a git-v1 copy of HEAD with no
    second look at the owner's tree.
    """
    repo = Path(repo)
    head = materialise.resolve(repo, "HEAD")["commit"]
    ls = subprocess.run(["git", "-C", str(repo), "ls-files", "-s", "-z"], capture_output=True, check=True).stdout
    index = []
    for rec in ls.split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, oid, stage = meta.decode().split(" ")
        index.append({"path": path.decode("utf-8", "surrogateescape"), "mode": mode, "oid": oid, "stage": int(stage)})
    head_tree = {}
    for mode, _typ, oid, rel in materialise.ls_tree(repo, head):
        head_tree[rel] = (mode, oid)
    overlay = []
    total = 0
    # index against HEAD: entries whose blob differs or that HEAD lacks, and HEAD paths the index lacks
    index_paths = {e["path"] for e in index}
    for e in index:
        ht = head_tree.get(e["path"])
        if ht is None or ht[1] != e["oid"] or ht[0] != e["mode"]:
            blob = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", e["oid"]], capture_output=True, check=True).stdout
            total += len(blob)
            overlay.append({"op": "index", "path": e["path"], "mode": e["mode"], "content_b64": base64.b64encode(blob).decode()})
    for rel in head_tree:
        if rel not in index_paths:
            overlay.append({"op": "index-delete", "path": rel})
    # worktree against index
    wt = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", "-z"], capture_output=True, check=True).stdout
    for rec in wt.split(b"\0"):
        if not rec:
            continue
        rel = rec.decode("utf-8", "surrogateescape")
        p = repo / rel
        if p.is_file():
            data = p.read_bytes()
            total += len(data)
            overlay.append({"op": "worktree", "path": rel, "mode": "100755" if os.access(p, os.X_OK) else "100644",
                            "content_b64": base64.b64encode(data).decode()})
        else:
            overlay.append({"op": "worktree-delete", "path": rel})
    if total > MAX_OVERLAY_BYTES:
        raise VerifyError(f"the dirty overlay carries {total} bytes, over {MAX_OVERLAY_BYTES}; commit first")
    manifest = {"kind": "dirty-v1", "base": head,
                "index": sorted(index, key=lambda e: (e["path"], e["stage"])),
                "overlay": sorted(overlay, key=lambda o: (o["path"], o["op"]))}
    manifest["subject_id"] = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return manifest


def apply_overlay(copy, frozen: dict) -> None:
    """Rebuild a frozen dirty subject on a git-v1 copy of its base."""
    copy = Path(copy)
    for o in frozen["overlay"]:
        p = copy / o["path"]
        if o["op"] in ("index", "worktree"):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(base64.b64decode(o["content_b64"]))
            os.chmod(p, 0o755 if o.get("mode") == "100755" else 0o644)
            if o["op"] == "index":
                subprocess.run(["git", "-C", str(copy), "add", "--", o["path"]], check=True, capture_output=True)
        elif o["op"] == "index-delete":
            subprocess.run(["git", "-C", str(copy), "rm", "-q", "--cached", "--", o["path"]], check=True, capture_output=True)
            if p.exists():
                p.unlink()
        elif o["op"] == "worktree-delete":
            if p.exists():
                p.unlink()


def pin(repo, object_id: str) -> str:
    ref = f"{PIN_NAMESPACE}/{object_id}"
    subprocess.run(["git", "-C", str(repo), "update-ref", ref, object_id], check=True, capture_output=True)
    return ref


def close(repo, bad_object_id: str, fixed_subject, stim: dict, envelope: dict, *, work_root, hooks_dir,
          reads_history: bool, ledger_dir, replay=replay_once) -> dict:
    """Close: the same stimulus against the pinned bad subject and the frozen fixed one.

    fixed_subject is a commit id, or a frozen dirty manifest from freeze_dirty.
    """
    oracle_kind = envelope["oracle_kind"]
    n, k = envelope["repetition"]["n"], envelope["repetition"]["k"]
    dirty = isinstance(fixed_subject, dict)
    if dirty and reads_history:
        return {"status": NEEDS_COMMIT, "bad": bad_object_id, "fixed": fixed_subject["subject_id"],
                "detail": "the oracle reads history; a synthetic commit would invent the metadata under test"}
    bad_ref = pin(repo, bad_object_id)
    if dirty:
        Path(ledger_dir).mkdir(parents=True, exist_ok=True)
        (Path(ledger_dir) / f"subject-{fixed_subject['subject_id']}.json").write_text(
            json.dumps(fixed_subject, sort_keys=True), encoding="utf-8")
        fixed_id, overlay, fixed_base = fixed_subject["subject_id"], fixed_subject, fixed_subject["base"]
    else:
        fixed_id, overlay, fixed_base = fixed_subject, None, fixed_subject
        pin(repo, fixed_subject)
    env2 = dict(envelope)
    if dirty:
        env2["copy_profile"] = "git-v1"
    bad = [replay(repo, bad_object_id, stim, envelope, work_root=work_root, hooks_dir=hooks_dir) for _ in range(n)]
    fixed = [replay(repo, fixed_base, stim, env2, work_root=work_root, hooks_dir=hooks_dir, overlay=overlay)
             for _ in range(n)]
    if any(r.get("status") == BLOCKED_SANDBOX for r in bad + fixed):
        return {"status": BLOCKED_SANDBOX, "bad": bad_object_id, "fixed": fixed_id}
    bad_hits, bad_reached = _k_of_n(bad, oracle_kind, k)
    fixed_hits, _ = _k_of_n(fixed, oracle_kind, k)
    fixed_clear = (n - fixed_hits) >= k
    status = CLOSED if (bad_reached and fixed_clear) else STILL_OPEN
    return {"status": status, "bad": bad_object_id, "bad_ref": bad_ref, "fixed": fixed_id,
            "bad_hits": bad_hits, "fixed_hits": fixed_hits, "n": n, "k": k,
            "bad_replays": bad, "fixed_replays": fixed,
            "detail": None if bad_reached else "the bad subject no longer shows the break; the"
                                                " recipe is not reproducing and the close says nothing"}


# ------------------------------------------------------------------- ledger --

def append(ledger_path, row: dict) -> None:
    row = dict(row)
    row.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    p = Path(ledger_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")


def rows(ledger_path) -> list[dict]:
    p = Path(ledger_path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
