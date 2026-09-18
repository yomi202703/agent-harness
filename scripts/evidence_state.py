"""Generic evidence state machine for a blind observation run.

Phase 1 of `_dev/plan/rika-chan-parallel-blind-sweep.md`: a standalone
primitive, accepted on its own adversarial fixtures before anything is
integrated into rika-chan. It deliberately knows nothing about lanes, axes, or
maintenance passes; it knows only how to hold an evidence DAG honestly.

The six guards this exists to satisfy, from the 2026-07-20 quarantine:

  G1 host/PID-aware token-lock liveness and tomb cleanup
  G2 a content-stable double-sided snapshot
  G3 recursive semantic revalidation of the whole persisted evidence package
  G4 successful-only zero-check persistence
  G5 finalization binding all report, synthesis, zero-check, and closure evidence
  G6 current revalidation for dismissed findings after target changes

The design rule underneath all six: persisted state is never trusted as a
cache. Every load and every transition revalidates the whole package, so a
file edited behind our back is a hard error rather than an input.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import socket
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

SCHEMA_VERSION = 1

# Node kinds, in DAG order. A node may only be written once every kind before
# it is present, which is what stops a lane report from being back-dated under
# a synthesis that never saw it.
KIND_ORDER = ("catalog", "report", "synthesis", "zero_check", "closure")

# `zero_check` is the one stage a legitimate run can skip. A check exists only
# where there is something to check: it persists only when it passes (G4), and
# a pass needs the defect to be absent. A run whose promoted classes are all
# still present therefore produces no check at all, and requiring one made that
# run unable to record its closure - the ordinary shape of a run that found
# real work lost the record of what stayed open and why. Nothing is weakened by
# excusing it here: `class_closure.record_closure` independently refuses a
# `fixed` resolution whose class has no persisted passing check, so the
# guarantee lives where the claim is made rather than in this ordering rule.
# Finalization still demands a check when any class is `fixed`, and when
# nothing is open (a quiet run gets its node from `vacuous-check`). A run
# whose every promoted class is present or preserve has nothing to check and
# finalizes with those classes named as open.
OPTIONAL_KINDS = frozenset({"zero_check"})
FINAL = "finalization"


class EvidenceError(Exception):
    """Base class. Every failure here is fail-closed: refuse, never repair."""


class LockError(EvidenceError):
    pass


class CorruptStateError(EvidenceError):
    pass


class SnapshotUnstable(EvidenceError):
    pass


class DagViolation(EvidenceError):
    pass


# --------------------------------------------------------------------------
# G2: content-stable double-sided snapshot
# --------------------------------------------------------------------------


def _walk(target: Path) -> dict[str, str]:
    """One side of the snapshot: path -> content/symlink/mode fingerprint.

    Untracked files are included deliberately. A sweep that only sees tracked
    files calls a tree clean while an untracked edit sits in it.
    """
    out: dict[str, str] = {}
    for p in sorted(target.rglob("*")):
        rel = str(p.relative_to(target))
        if ".git" in p.parts:
            continue
        st = p.lstat()
        mode = stat.S_IMODE(st.st_mode)
        if stat.S_ISLNK(st.st_mode):
            out[rel] = f"link:{os.readlink(p)}:{mode:o}"
        elif p.is_dir():
            out[rel] = f"dir:{mode:o}"
        else:
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            out[rel] = f"file:{h}:{mode:o}"
    return out


def snapshot(target: Path) -> dict:
    """Fingerprint the target twice and require both sides to agree.

    A single pass cannot tell a stable tree from one being written during the
    walk; the second pass is what makes 'nothing moved under us' a claim
    rather than an assumption. Disagreement is an error, never a retry, because
    a tree that changed once will change again and the caller has to decide.
    """
    first = _walk(target)
    second = _walk(target)
    if first != second:
        moved = sorted(set(first) ^ set(second)) or sorted(
            k for k in first if first.get(k) != second.get(k)
        )
        raise SnapshotUnstable(
            f"target changed during snapshot: {moved[:5]}"
            + (f" (+{len(moved) - 5} more)" if len(moved) > 5 else "")
        )
    blob = json.dumps(first, sort_keys=True, separators=(",", ":"))
    return {
        "manifest_hash": hashlib.sha256(blob.encode()).hexdigest(),
        "entry_count": len(first),
        "entries": first,
    }


# --------------------------------------------------------------------------
# G1: host/PID-aware token lock with liveness and tomb cleanup
# --------------------------------------------------------------------------


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@dataclass(frozen=True)
class LockToken:
    host: str
    pid: int
    boot_id: str

    def to_json(self) -> dict:
        return {"host": self.host, "pid": self.pid, "boot_id": self.boot_id}

    @staticmethod
    def current() -> "LockToken":
        return LockToken(host=socket.gethostname(), pid=os.getpid(), boot_id=_boot_id())


def _boot_id() -> str:
    """Distinguish a live PID from a recycled one after a reboot.

    Without this, a stale lock whose PID has been reused by an unrelated
    process reads as alive forever and the run can never recover.
    """
    try:
        out = subprocess.run(
            ["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5
        )
        if out.returncode == 0 and out.stdout.strip():
            return hashlib.sha256(out.stdout.strip().encode()).hexdigest()[:16]
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        return hashlib.sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest()[:16]
    except OSError:
        return "unknown"


def _atomic_write(path: Path, payload: dict) -> None:
    """Write via temp + rename so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(payload, fh, sort_keys=True, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CorruptStateError(f"unreadable state at {path}: {exc}") from exc


class _Lock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.token = LockToken.current()

    def acquire(self) -> None:
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                if self._reap_if_dead():
                    continue
                held = _read_json(self.path).get("owner", {})
                raise LockError(
                    f"run is locked by a live owner: host={held.get('host')} pid={held.get('pid')}"
                )
            except OSError as exc:  # pragma: no cover - filesystem-dependent
                if exc.errno == errno.EEXIST:
                    continue
                raise
            with os.fdopen(fd, "w") as fh:
                json.dump({"owner": self.token.to_json()}, fh, sort_keys=True)
            return

    def _reap_if_dead(self) -> bool:
        """Remove the tomb of an owner that cannot still be running.

        Only same-host, same-boot owners can be judged. A lock held by another
        host is never reaped: we cannot see its process table, and guessing
        there would let two hosts sweep one target at once.
        """
        try:
            held = _read_json(self.path).get("owner", {})
        except FileNotFoundError:
            return True
        except CorruptStateError:
            raise
        if held.get("host") != self.token.host:
            return False
        if held.get("boot_id") != self.token.boot_id:
            self.path.unlink(missing_ok=True)
            return True
        pid = held.get("pid")
        if not isinstance(pid, int) or not _pid_alive(pid):
            self.path.unlink(missing_ok=True)
            return True
        return False

    def assert_held(self) -> None:
        held = _read_json(self.path).get("owner", {})
        if held != self.token.to_json():
            raise LockError(f"lock is no longer ours: {held}")

    def release(self) -> None:
        try:
            held = _read_json(self.path).get("owner", {})
        except FileNotFoundError:
            return
        if held == self.token.to_json():
            self.path.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# G3/G4/G5/G6: the run state
# --------------------------------------------------------------------------



def _enclosing_repo(path: Path) -> Path | None:
    """The nearest ancestor of `path` (inclusive) that is a git worktree, if any.

    The original guard asked only that state not sit inside the TARGET, which a
    relative root satisfies for free whenever the caller happens to be standing
    somewhere else: `.` resolves to the caller's directory, the state directory
    appears untracked at some repository's root, and the next commit there --
    frequently a parallel session's -- carries it off. Measured four times. The
    property that actually matters is the one checked here, and it does not
    depend on how the argument was spelled.
    """
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None

class RunState:
    """One blind-observation run's evidence package.

    State lives outside the target worktree and outside its git common
    directory, so a sweep never writes into the thing it is observing.
    """

    def __init__(self, root: Path, run_id: str, target: Path) -> None:
        self.dir = Path(root) / run_id
        self.target = Path(target).resolve()
        self.run_id = run_id
        self._lock = _Lock(self.dir / "lock.json")

    # -- construction ------------------------------------------------------

    @classmethod
    def create(cls, root: Path, run_id: str, target: Path) -> "RunState":
        target = Path(target).resolve()
        root = Path(root).resolve()
        if root == target or root.is_relative_to(target):
            raise EvidenceError(
                f"run state must live outside the target: root={root} target={target}"
            )
        enclosing = _enclosing_repo(root)
        if enclosing is not None:
            raise EvidenceError(
                f"run state must not live inside a repository: root={root} sits under "
                f"{enclosing}. Pass an absolute path under ~/.local/state/agent-harness/"
                "blind-sweep. A relative root such as `.` resolves to wherever the "
                "caller is standing, and the run's untracked state is then swept into "
                "that repository's next commit."
            )
        self = cls(root, run_id, target)
        try:
            self.dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise EvidenceError(f"run {run_id} already exists at {self.dir}") from exc
        self._lock.acquire()
        _atomic_write(
            self.dir / "run.json",
            {
                "schema": SCHEMA_VERSION,
                "run_id": run_id,
                "target": str(target),
                "snapshot": snapshot(target),
                "nodes": {},
                "final": None,
            },
        )
        return self

    @classmethod
    def open(cls, root: Path, run_id: str) -> "RunState":
        head = _read_json(Path(root) / run_id / "run.json")
        self = cls(Path(root), run_id, Path(head["target"]))
        self._lock.acquire()
        self._load()  # G3: revalidate on load, never trust as cache
        return self

    # -- persistence -------------------------------------------------------

    def _load(self) -> dict:
        doc = _read_json(self.dir / "run.json")
        if doc.get("schema") != SCHEMA_VERSION:
            raise CorruptStateError(f"unknown schema {doc.get('schema')!r}")
        self._validate(doc)
        return doc

    def _save(self, doc: dict) -> None:
        self._lock.assert_held()
        self._validate(doc)
        _atomic_write(self.dir / "run.json", doc)

    def _validate(self, doc: dict) -> None:
        """G3: recursive semantic revalidation of the entire package.

        Not a schema check on the node being written. Every node is re-read
        every time, so corruption introduced out of band surfaces on the next
        transition instead of riding along inside a finalization.
        """
        for required in ("run_id", "target", "snapshot", "nodes"):
            if required not in doc:
                raise CorruptStateError(f"missing {required!r} in run state")
        snap = doc["snapshot"]
        if not isinstance(snap, dict) or "manifest_hash" not in snap:
            raise CorruptStateError("malformed snapshot")
        nodes = doc["nodes"]
        if not isinstance(nodes, dict):
            raise CorruptStateError("malformed nodes")
        seen_kinds: set[str] = set()
        for name, node in nodes.items():
            if not isinstance(node, dict):
                raise CorruptStateError(f"malformed node {name!r}")
            for required in ("kind", "snapshot_hash", "payload"):
                if required not in node:
                    raise CorruptStateError(f"node {name!r} missing {required!r}")
            kind = node["kind"]
            if kind not in KIND_ORDER:
                raise CorruptStateError(f"node {name!r} has unknown kind {kind!r}")
            # G6: every node records the manifest it was observed against, so a
            # target that moved invalidates the finding rather than outliving it.
            if node["snapshot_hash"] != snap["manifest_hash"]:
                raise DagViolation(
                    f"node {name!r} was recorded against a different target state"
                )
            if kind == "zero_check" and node["payload"].get("passed") is not True:
                # G4: a failed zero-check must never reach trusted state. It is
                # a finding to be adjudicated, not evidence to be trusted, and
                # this runs before any write so it never reaches disk either.
                raise DagViolation(
                    f"zero_check {name!r} persisted without passing; "
                    "a failed check is a finding, not trusted state"
                )
            seen_kinds.add(kind)
        for i, kind in enumerate(KIND_ORDER):
            if kind in seen_kinds and i > 0:
                missing = [k for k in KIND_ORDER[:i]
                           if k not in seen_kinds and k not in OPTIONAL_KINDS]
                if missing:
                    raise DagViolation(f"{kind!r} present but {missing} absent")

    # -- transitions -------------------------------------------------------

    def put(self, name: str, kind: str, payload: dict) -> None:
        if kind not in KIND_ORDER:
            raise EvidenceError(f"unknown kind {kind!r}")
        doc = self._load()
        if name in doc["nodes"]:
            raise DagViolation(f"node {name!r} already recorded; evidence is append-only")
        if doc.get("final"):
            raise DagViolation("run is finalized; no further evidence")
        # A failed zero-check is rejected by _validate below, which runs before
        # anything is written. There is deliberately no second check here: a
        # duplicate guard that no test can distinguish is dead code, and this
        # one was removed after a mutation run showed removing it changed
        # nothing observable.
        doc["nodes"][name] = {
            "kind": kind,
            "snapshot_hash": doc["snapshot"]["manifest_hash"],
            "payload": payload,
        }
        self._save(doc)

    def nodes(self, kind: str | None = None) -> dict:
        doc = self._load()
        return {
            k: v for k, v in doc["nodes"].items() if kind is None or v["kind"] == kind
        }

    def manifest(self) -> dict:
        """The frozen snapshot, through the same validated load as every read."""
        doc = self._load()
        return {"manifest_hash": doc["snapshot"]["manifest_hash"],
                "entries": dict(doc["snapshot"]["entries"])}

    def finalize(self) -> dict:
        """G5: the only place the word clean may be produced.

        Binds every node to a target that is still in the state they were all
        observed against. A lane, a zero-check, or a class closure returns a
        local result; the global verdict is this and nothing else.
        """
        doc = self._load()
        if doc.get("final"):
            raise DagViolation("already finalized")
        # G6: the target must still be what every node was recorded against.
        current = snapshot(self.target)
        if current["manifest_hash"] != doc["snapshot"]["manifest_hash"]:
            raise DagViolation(
                "target changed since observation; every finding, including "
                "dismissals, must be rechecked against current evidence"
            )
        present = {n["kind"] for n in doc["nodes"].values()}
        open_map: dict[str, str] = {}
        has_fixed = False
        for node in doc["nodes"].values():
            if node["kind"] != "closure":
                continue
            payload = node.get("payload") or {}
            resolutions = payload.get("resolutions") or {}
            if not isinstance(resolutions, dict):
                resolutions = {}
            for spec in resolutions.values():
                if isinstance(spec, dict) and spec.get("resolution") == "fixed":
                    has_fixed = True
            for cid in payload.get("open") or []:
                spec = resolutions.get(cid, {})
                kind = spec.get("resolution") if isinstance(spec, dict) else None
                if kind not in ("present", "preserve"):
                    raise DagViolation(
                        f"cannot finalize: class {cid!r} has no resolution"
                    )
                open_map[cid] = kind
        missing = [k for k in KIND_ORDER if k not in present]
        if open_map and not has_fixed:
            missing = [k for k in missing if k != "zero_check"]
        if missing:
            raise DagViolation(f"cannot finalize: no {missing} evidence")
        verdict = {
            "clean": not bool(open_map),
            "run_id": self.run_id,
            "manifest_hash": doc["snapshot"]["manifest_hash"],
            "bound_nodes": sorted(doc["nodes"]),
        }
        if open_map:
            verdict["open"] = open_map
        doc["final"] = verdict
        self._save(doc)
        return verdict

    def release(self) -> None:
        self._lock.release()

    def __enter__(self) -> "RunState":
        return self

    def __exit__(self, *_exc) -> None:
        self.release()
