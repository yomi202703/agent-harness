"""Portable mutation locking, fingerprints, and atomic state writes."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import shutil
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


def lexists(path: Path) -> bool:
    return os.path.lexists(path)


def fingerprint(path: Path) -> dict[str, str]:
    """Describe the exact object at path without following its final symlink."""
    if not lexists(path):
        return {"kind": "absent"}
    if path.is_symlink():
        return {"kind": "symlink", "target": os.readlink(path)}
    digest = hashlib.sha256()
    if path.is_file():
        digest.update(path.read_bytes())
        return {"kind": "file", "sha256": digest.hexdigest()}
    for child in sorted(path.rglob("*"), key=lambda item: item.as_posix()):
        relative = child.relative_to(path).as_posix()
        digest.update(relative.encode())
        if child.is_symlink():
            digest.update(b"L")
            digest.update(os.readlink(child).encode())
        elif child.is_file():
            digest.update(b"F")
            digest.update(child.read_bytes())
        elif child.is_dir():
            digest.update(b"D")
    return {"kind": "directory", "sha256": digest.hexdigest()}


def fingerprints_agree(
    path: Path, live: dict[str, str], expected: dict[str, str]
) -> bool:
    """Whether two fingerprints of `path` describe the same object.

    A symlink's fingerprint records its target verbatim, so a link written
    relative and a record written absolute disagree while naming the same file.
    That is not a hypothetical: a managed-state record is written from the
    intended source, which is always absolute, while a link put there by an
    earlier tool or by hand can be relative, and every such pair reads as a
    collision to a caller that compares the dicts.

    The forgiveness is lexical on purpose. Only the spelling of a symlink target
    is resolved, against the link's own directory; intermediate symlinks are not
    followed, and files and directories keep comparing by digest, so a changed
    byte is still a difference.
    """
    if live == expected:
        return True
    if live.get("kind") != "symlink" or expected.get("kind") != "symlink":
        return False
    base = os.path.dirname(os.path.abspath(path))

    def resolved(target: str | None) -> str | None:
        if target is None:
            return None
        return os.path.normpath(os.path.join(base, target))

    return resolved(live.get("target")) == resolved(expected.get("target"))


def atomic_write_json(path: Path, value: Any, *, mode: int | None = None) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n", mode=mode)


def atomic_write_text(path: Path, value: str, *, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f".{path.name}.write-{uuid.uuid4().hex[:8]}"
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    if mode is not None:
        temporary.chmod(mode)
    os.replace(temporary, path)
    if hasattr(os, "O_DIRECTORY"):
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def _owner_alive(owner: dict[str, Any]) -> bool:
    try:
        created = dt.datetime.fromisoformat(str(owner["created_at"]))
        age = dt.datetime.now(dt.timezone.utc) - created.astimezone(dt.timezone.utc)
        if age.total_seconds() > 6 * 60 * 60:
            return False
    except (KeyError, TypeError, ValueError):
        pass
    if owner.get("hostname") != platform.node():
        return True
    try:
        pid = int(owner["pid"])
        os.kill(pid, 0)
        return True
    except (KeyError, TypeError, ValueError, ProcessLookupError):
        return False
    except PermissionError:
        return True


@contextmanager
def mutation_lock(state_root: Path, *, timeout: float = 10.0) -> Iterator[None]:
    """Serialize all harness mutations with an atomic, recoverable directory lock."""
    lock = state_root / "mutation.lock"
    owner_path = lock / "owner.json"
    token = uuid.uuid4().hex
    deadline = time.monotonic() + timeout
    while True:
        try:
            lock.mkdir(parents=True)
            atomic_write_json(
                owner_path,
                {
                    "token": token,
                    "pid": os.getpid(),
                    "hostname": platform.node(),
                    "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                },
            )
            break
        except FileExistsError:
            try:
                owner = json.loads(owner_path.read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
                owner = {}
            if owner and not _owner_alive(owner):
                stale = state_root / f"mutation.lock.stale-{uuid.uuid4().hex[:8]}"
                try:
                    os.replace(lock, stale)
                    shutil.rmtree(stale)
                    continue
                except (FileNotFoundError, OSError):
                    pass
            if time.monotonic() >= deadline:
                detail = (
                    f" pid={owner.get('pid')} host={owner.get('hostname')}"
                    if owner
                    else ""
                )
                raise TimeoutError(f"agent-harness mutation lock is busy:{detail}")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            current = json.loads(owner_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
            current = {}
        if current.get("token") == token:
            shutil.rmtree(lock)
