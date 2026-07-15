#!/usr/bin/env python3
"""Crash-recoverable execution for classified self-harness proposals."""

from __future__ import annotations

import ctypes
import fcntl
import hashlib
import importlib.util
import json
import os
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable


def _load_policy():
    path = Path(__file__).with_name("proposal_policy.py")
    spec = importlib.util.spec_from_file_location("self_harness_executor_policy", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load proposal policy: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


POLICY = _load_policy()
ValidationRunner = Callable[[Path, dict[str, Any]], tuple[bool, Any]]
EXECUTION_IGNORABLE_REASONS = {
    "missing_evidence", "malformed_evidence", "malformed_evidence_count",
    "malformed_evidence_ids", "malformed_evidence_rationale", "inconsistent_evidence_count",
}
JOURNAL_PHASES = {
    "prepared": {"replaced", "restored_failure", "conflict"},
    "replaced": {"validated_success", "validated_failure", "restored_failure", "conflict"},
    "validated_success": {"state_written", "conflict"},
    "validated_failure": {"restored_failure", "rollback_failed", "conflict"},
    "rollback_failed": {"restored_failure", "conflict"},
    "conflict": {"restored_failure"},
    "restored_failure": {"rollback_state_written"},
    "state_written": {"report_bound"},
    "rollback_state_written": {"report_bound"},
    "report_bound": {"report_written"},
    "report_written": {"complete"},
    "complete": {"manual_rollback_prepared"},
    "manual_rollback_prepared": {"manual_target_restored"},
    "manual_target_restored": {"rollback_state_written"},
}


class TargetConflictError(RuntimeError):
    """The pathname no longer denotes the approved baseline snapshot."""

    def __init__(self, content: bytes, mode: int, detail: str,
                 retained_content: bytes | None = None, retained_mode: int | None = None,
                 staging_path: Path | None = None):
        super().__init__(detail)
        self.content = content
        self.mode = mode
        self.detail = detail
        self.retained_content = retained_content
        self.retained_mode = retained_mode
        self.staging_path = staging_path


class ExchangeInterruptedError(RuntimeError):
    """An exchange happened, so both pathname entries must remain recoverable."""

    def __init__(self, staging_path: Path, detail: str):
        super().__init__(detail)
        self.staging_path = staging_path
        self.detail = detail


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _real_directory(path: Path, root: Path | None = None, create: bool = True) -> Path:
    """Return a real directory, rejecting a symlink at the directory boundary."""
    raw = path.expanduser().absolute()
    if not raw.exists() and not raw.is_symlink() and create:
        missing = []
        cursor = raw
        while not cursor.exists():
            missing.append(cursor)
            cursor = cursor.parent
        for directory in reversed(missing):
            try:
                directory.mkdir(mode=0o700)
            except FileExistsError:
                if not directory.is_dir() or directory.is_symlink():
                    raise
            parent_fd = os.open(directory.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(parent_fd)
            finally:
                os.close(parent_fd)
    if raw.is_symlink() or not raw.is_dir():
        raise ValueError(f"private path is not a real directory: {raw}")
    resolved = raw.resolve()
    if root is not None and (resolved == root or not _inside(resolved, root)):
        raise ValueError(f"private path escapes local root: {raw}")
    raw.chmod(0o700)
    return resolved


def _local_root(path: str | Path) -> Path:
    return _real_directory(Path(path))


def _child_dir(local_root: str | Path, *parts: str) -> Path:
    root = _local_root(local_root)
    current = root
    for part in parts:
        if not part or part in {".", ".."} or "/" in part:
            raise ValueError(f"invalid private path component: {part}")
        current = _real_directory(current / part, root=root)
    return current


def atomic_private_json(path: Path, value: Any, local_root: str | Path) -> None:
    root = _local_root(local_root)
    parent = path.parent.absolute()
    if parent.is_symlink() or parent.resolve() != parent or not _inside(parent, root):
        raise ValueError(f"private artifact path escapes local root: {path}")
    _real_directory(parent, root=root)
    content = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    _atomic_bytes(path, content, 0o600)


def _atomic_bytes(path: Path, content: bytes, mode: int) -> None:
    """Atomically replace ``path`` without destructively cleaning a temp name.

    The temporary lives in the destination directory so replacement is atomic.
    Once it is created, however, its pathname is mutable shared state: after a
    successful replace, or after any failure, another writer can recreate or
    replace that name.  Never unlink it by pathname in cleanup.  A failed write
    may therefore leave an owned temporary behind, which is preferable to
    deleting an entry now owned by another writer.  Successful replacement
    consumes the owned entry and any later entry remains reachable.
    """
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    directory = os.open(path.parent, flags)
    temporary = f".{path.name}.tmp-{uuid.uuid4().hex}"
    file_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_CLOEXEC"):
        file_flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        file_flags |= os.O_NOFOLLOW
    descriptor = None
    try:
        descriptor = os.open(temporary, file_flags, mode, dir_fd=directory)
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        if descriptor is not None:
            os.close(descriptor)
        os.close(directory)


def _exchange_names(directory: int, first: str, second: str) -> None:
    """Atomically exchange two directory entries without discarding either inode."""
    libc = ctypes.CDLL(None, use_errno=True)
    first_bytes = os.fsencode(first)
    second_bytes = os.fsencode(second)
    if hasattr(libc, "renameatx_np"):
        operation = libc.renameatx_np
        operation.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        operation.restype = ctypes.c_int
        result = operation(directory, first_bytes, directory, second_bytes, 0x00000002)
    elif hasattr(libc, "renameat2"):
        operation = libc.renameat2
        operation.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        operation.restype = ctypes.c_int
        result = operation(directory, first_bytes, directory, second_bytes, 0x00000002)
    else:
        raise OSError("atomic pathname exchange is unavailable")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def _atomic_compare_exchange(path: Path, expected: bytes, content: bytes, mode: int,
                             staging_path: Path | None = None,
                             quarantine_path: Path | None = None) -> None:
    """Install content only if the atomically displaced pathname matches expected.

    The exchange retains the old pathname inode under a temporary name. If that
    displaced value is not the approved snapshot, a second exchange restores it
    before returning a conflict. This closes the concrete read-then-replace race.
    POSIX has no universal pathname CAS, so platforms without an exchange rename
    primitive fail closed instead of using a lossy replacement.
    """
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    directory = os.open(path.parent, flags)
    if staging_path is None:
        staging_path = path.parent / f".{path.name}.exchange-{uuid.uuid4().hex}"
    if staging_path.parent.resolve() != path.parent.resolve() or staging_path.name in {"", ".", ".."}:
        raise ValueError("exchange staging path must share the target directory")
    temporary = staging_path.name
    file_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    file_flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = None
    exchanged = False
    try:
        descriptor = os.open(temporary, file_flags, mode, dir_fd=directory)
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # From this point the syscall outcome must be treated as uncertain. A
        # wrapper or platform error may arrive after the namespace operation.
        exchanged = True
        try:
            _exchange_names(directory, path.name, temporary)
        except Exception as exc:
            raise ExchangeInterruptedError(staging_path, f"atomic exchange interrupted: {exc}") from exc
        try:
            os.fsync(directory)
            displaced_path = path.parent / temporary
            displaced, displaced_mode = _read_regular_nofollow(displaced_path)
            if displaced != expected:
                # Restore the exact displaced entry. The candidate stays under
                # the staging name until the durable conflict record is bound.
                _exchange_names(directory, path.name, temporary)
                os.fsync(directory)
                restored, restored_mode = _read_regular_nofollow(path)
                retained, retained_mode = _read_regular_nofollow(path.parent / temporary)
                if restored != displaced or restored_mode != displaced_mode:
                    raise TargetConflictError(
                        restored, restored_mode, "displaced target could not be restored exactly",
                        retained, retained_mode, staging_path,
                    )
                raise TargetConflictError(
                    restored, restored_mode, "target changed after final baseline read",
                    retained, retained_mode, staging_path,
                )
            if displaced_mode != mode:
                _exchange_names(directory, path.name, temporary)
                os.fsync(directory)
                restored, restored_mode = _read_regular_nofollow(path)
                retained, retained_mode = _read_regular_nofollow(path.parent / temporary)
                raise TargetConflictError(
                    restored, restored_mode, "target mode changed after final baseline read",
                    retained, retained_mode, staging_path,
                )
            if quarantine_path is None:
                raise ValueError("exchange quarantine path is required")
            _cleanup_exchange_staging(staging_path, quarantine_path)
            exchanged = False
        except TargetConflictError:
            raise
        except Exception as exc:
            # Never remove the staging entry after an exchange. It may be the
            # sole pathname that still owns displaced third-party bytes.
            raise ExchangeInterruptedError(staging_path, f"atomic exchange interrupted: {exc}") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        # A staging pathname is never unlinked here. Before an exchange it may
        # have been replaced by another writer; after an exchange it may own
        # the only reachable copy of displaced bytes. Safe disposal is an
        # atomic, non-overwriting quarantine or a harmless entry left in place.
        os.close(directory)


def _read_regular_nofollow(path: Path) -> tuple[bytes, int]:
    flags = os.O_RDONLY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"not a regular file: {path}")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks), stat.S_IMODE(info.st_mode)
    finally:
        os.close(descriptor)


@contextmanager
def _target_transaction(local_root: str | Path, target: Path):
    lock_dir = _child_dir(local_root, "target-locks")
    lock_name = hashlib.sha256(str(target.resolve()).encode("utf-8")).hexdigest() + ".lock"
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(lock_dir / lock_name, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def restore_backup_bytes(content: bytes, target: Path, mode: int) -> None:
    _atomic_bytes(target, content, mode)


def restore_backup(backup: Path, target: Path, mode: int, verified_content: bytes | None = None) -> None:
    content = verified_content
    if content is None:
        content, _ = _read_regular_nofollow(backup)
    restore_backup_bytes(content, target, mode)


def _artifact_path(local_root: str | Path, kind: str, dedup_key: str) -> Path:
    return _child_dir(local_root, kind) / f"{dedup_key}.json"


def _append_state(record: dict[str, Any], new_state: str, path: Path) -> None:
    current = record["delivery_state"]
    failed_attempt = record.get("application")
    restored_failed_attempt = (
        new_state == "rolled_back" and current in {"pending", "asked"}
        and isinstance(failed_attempt, dict)
        and failed_attempt.get("validation_passed") is False
        and failed_attempt.get("rollback_succeeded") is True
    )
    if new_state not in POLICY.TRANSITIONS.get(current, set()) and not restored_failed_attempt:
        raise ValueError(f"invalid proposal transition: {current} -> {new_state}")
    record["delivery_state"] = new_state
    record["updated_at"] = POLICY.now_iso()
    record["history"] = list(record["history"]) + [{
        "state": new_state, "at": record["updated_at"], "evidence_key": record["evidence_key"],
    }]
    POLICY.atomic_json(path, record)


def _execution_reasons(record: dict[str, Any], canonical_root: str | Path) -> list[str]:
    proposal = dict(record["proposal"])
    proposal["risk_reasons"] = []
    classified = POLICY.classify_proposal(proposal, canonical_root)
    return sorted(set(classified["risk_reasons"]) - EXECUTION_IGNORABLE_REASONS)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid private artifact: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"invalid private artifact: {path}")
    return value


def _write_question(local_root: str | Path, record: dict[str, Any]) -> Path:
    path = _artifact_path(local_root, "questions", record["dedup_key"])
    if path.is_symlink():
        raise ValueError("question artifact is a symlink")
    command = record.get("command") if isinstance(record.get("command"), dict) else None
    resolution = None
    resolution_phase = "open"
    if command is not None and command.get("status") == "complete":
        resolution = command.get("desired_state")
        resolution_phase = "complete"
    elif record.get("delivery_state") in {"applied", "rolled_back"}:
        resolution = record["delivery_state"]
        resolution_phase = "complete"
    artifact = {
        "schema": "self-harness-question/v1", "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"], "target": record["proposal"]["target"],
        "change_type": record["proposal"]["change_type"], "old_text": record["proposal"]["old_text"],
        "new_text": record["proposal"]["new_text"], "risk_reasons": record["risk_reasons"],
        "proposal_binding": _digest(record["proposal"]),
        "created_at": record.get("question_created_at") or POLICY.now_iso(),
        "resolution": resolution, "resolution_phase": resolution_phase,
    }
    if resolution is not None:
        artifact["resolved_at"] = command.get("completed_at") if command is not None else POLICY.now_iso()
    atomic_private_json(path, artifact, local_root)
    return path


def _validate_open_question(local_root: str | Path, record: dict[str, Any]) -> None:
    path = _artifact_path(local_root, "questions", record["dedup_key"])
    if path.is_symlink():
        raise ValueError("question artifact is a symlink")
    artifact = _read_json(path)
    expected = {
        "schema": "self-harness-question/v1", "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"], "target": record["proposal"]["target"],
        "change_type": record["proposal"]["change_type"], "old_text": record["proposal"]["old_text"],
        "new_text": record["proposal"]["new_text"], "risk_reasons": record["risk_reasons"],
        "proposal_binding": _digest(record["proposal"]), "created_at": record.get("question_created_at"),
        "resolution": None, "resolution_phase": "open",
    }
    if artifact != expected:
        raise ValueError("question artifact binding mismatch")


def _validate_command(record: dict[str, Any]) -> dict[str, Any] | None:
    command = record.get("command")
    if command is None:
        return None
    if not isinstance(command, dict):
        raise ValueError("invalid durable owner command")
    desired = command.get("desired_state")
    expected = {
        "schema": "self-harness-owner-command/v1",
        "dedup_key": record["dedup_key"],
        "proposal_binding": _digest(record["proposal"]),
        "prior_state": "asked",
    }
    allowed = set(expected) | {"command_id", "response", "desired_state", "status", "prepared_at"}
    if command.get("status") == "complete":
        allowed.add("completed_at")
    if (set(command) != allowed
            or any(command.get(key) != value for key, value in expected.items())
            or desired not in {"observed", "rejected"}
            or command.get("response") != {"observed": "observe", "rejected": "reject"}[desired]
            or command.get("status") not in {"prepared", "complete"}
            or not isinstance(command.get("command_id"), str)
            or not command["command_id"]
            or not isinstance(command.get("prepared_at"), str)
            or not command["prepared_at"]
            or (command.get("status") == "complete"
                and (not isinstance(command.get("completed_at"), str) or not command["completed_at"]))):
        raise ValueError("invalid durable owner command")
    return command


def _prepare_question_resolution(record: dict[str, Any], state_path: Path, response: str) -> None:
    desired = "observed" if response == "observe" else "rejected"
    record["command"] = {
        "schema": "self-harness-owner-command/v1", "command_id": uuid.uuid4().hex,
        "dedup_key": record["dedup_key"], "proposal_binding": _digest(record["proposal"]),
        "prior_state": "asked", "response": response, "desired_state": desired,
        "status": "prepared", "prepared_at": POLICY.now_iso(),
    }
    POLICY.atomic_json(state_path, record)


def _recover_question_resolution(local_root: str | Path, record: dict[str, Any], state_path: Path) -> None:
    command = _validate_command(record)
    if command is None:
        return
    desired = command["desired_state"]
    if record["delivery_state"] == "asked" and desired in {"observed", "rejected"}:
        _append_state(record, desired, state_path)
    if record["delivery_state"] != desired:
        raise ValueError("owner command conflicts with durable state")
    command["status"] = "complete"
    command.setdefault("completed_at", POLICY.now_iso())
    POLICY.atomic_json(state_path, record)
    _write_question(local_root, record)


def _write_report(local_root: str | Path, record: dict[str, Any], report: dict[str, Any]) -> Path:
    path = _artifact_path(local_root, "applied-reports", record["dedup_key"])
    value = {
        "schema": "self-harness-application-report/v1", "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"], "target": record["proposal"]["target"],
        "reported_at": POLICY.now_iso(), **report,
    }
    atomic_private_json(path, value, local_root)
    return path


def _transaction_paths(local_root: str | Path, rollback_id: str) -> tuple[Path, Path, Path, Path]:
    transaction = _child_dir(local_root, "transactions", rollback_id)
    return transaction, transaction / "manifest.json", transaction / "journal.json", transaction / "backup"


def _journal_binding(record: dict[str, Any], application: dict[str, Any]) -> str:
    return _digest({
        "dedup_key": record["dedup_key"], "proposal_id": record["proposal_id"],
        "proposal_binding": _digest(record["proposal"]), "rollback_id": application["rollback_id"],
        "manifest_sha256": application["manifest_sha256"], "target": record["proposal"]["target"],
    })


def _write_journal(local_root: str | Path, journal_path: Path, manifest_sha256: str, phase: str,
                   *, record: dict[str, Any], history: list[str] | None = None, **_extra: Any) -> None:
    application = record["application"]
    phase_history = list(history if history is not None else application["phase_history"])
    atomic_private_json(journal_path, {
        "schema": "self-harness-mutation-journal/v2", "manifest_sha256": manifest_sha256,
        "dedup_key": record["dedup_key"], "rollback_id": application["rollback_id"],
        "target": record["proposal"]["target"], "intent": "mutation_recovery_only",
        "phase": phase, "phase_history": phase_history,
        "state_binding": _journal_binding(record, application), "updated_at": POLICY.now_iso(),
    }, local_root)


def _validate_phase_history(history: Any, current: str) -> list[str]:
    if (not isinstance(history, list) or not history or history[0] != "prepared"
            or history[-1] != current or any(not isinstance(item, str) for item in history)):
        raise ValueError("invalid transaction phase history")
    for before, after in zip(history, history[1:]):
        if after not in JOURNAL_PHASES.get(before, set()):
            raise ValueError("invalid transaction phase graph")
    return history


def _validate_journal(record: dict[str, Any], journal: dict[str, Any]) -> bool:
    application = record["application"]
    state_phase = application.get("phase")
    state_history = _validate_phase_history(application.get("phase_history"), state_phase)
    required = {
        "schema", "manifest_sha256", "dedup_key", "rollback_id", "target", "intent",
        "phase", "phase_history", "state_binding", "updated_at",
    }
    if set(journal) != required:
        raise ValueError("invalid transaction journal schema")
    journal_history = _validate_phase_history(journal.get("phase_history"), journal.get("phase"))
    is_prefix = len(journal_history) < len(state_history) and state_history[:len(journal_history)] == journal_history
    if journal_history != state_history and not is_prefix:
        raise ValueError("transaction journal phase conflicts with durable state")
    checks = (
        journal.get("schema") == "self-harness-mutation-journal/v2",
        journal.get("manifest_sha256") == application.get("manifest_sha256"),
        journal.get("dedup_key") == record["dedup_key"],
        journal.get("rollback_id") == application.get("rollback_id"),
        journal.get("target") == record["proposal"]["target"],
        journal.get("intent") == "mutation_recovery_only",
        journal.get("state_binding") == _journal_binding(record, application),
        isinstance(journal.get("updated_at"), str) and bool(journal.get("updated_at")),
    )
    if not all(checks):
        raise ValueError("transaction journal binding mismatch")
    return is_prefix


def _set_phase(local_root: str | Path, state_path: Path, record: dict[str, Any],
               journal_path: Path, phase: str, **application_updates: Any) -> None:
    application = record["application"]
    current = application["phase"]
    if phase not in JOURNAL_PHASES.get(current, set()):
        raise ValueError(f"invalid transaction phase: {current} -> {phase}")
    application.update(application_updates)
    application["phase"] = phase
    application["phase_history"] = list(application["phase_history"]) + [phase]
    POLICY.atomic_json(state_path, record)
    _write_journal(local_root, journal_path, application["manifest_sha256"], phase, record=record)


def _load_bound_transaction(local_root: str | Path, record: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], Path, Path, bytes]:
    application = record.get("application")
    if not isinstance(application, dict):
        raise ValueError("missing application record")
    rollback_id = application.get("rollback_id")
    if not isinstance(rollback_id, str) or not rollback_id or "/" in rollback_id or rollback_id in {".", ".."}:
        raise ValueError("invalid rollback id")
    transaction, manifest_path, journal_path, expected_backup = _transaction_paths(local_root, rollback_id)
    manifest = _read_json(manifest_path)
    journal = _read_json(journal_path)
    manifest_sha256 = _digest(manifest)
    expected_target = str(Path(record["proposal"]["target"]).expanduser().resolve())
    expected_staging = str(
        Path(expected_target).parent / f".{Path(expected_target).name}.exchange-{rollback_id}"
    )
    expected_retained = str(transaction / "retained-conflict")
    expected_quarantine = str(transaction / "exchange-quarantine")
    checks = (
        application.get("manifest_sha256") == manifest_sha256,
        journal.get("manifest_sha256") == manifest_sha256,
        manifest.get("dedup_key") == record["dedup_key"],
        manifest.get("proposal_id") == record["proposal_id"],
        manifest.get("target") == expected_target,
        manifest.get("backup") == str(expected_backup),
        application.get("backup") == str(expected_backup),
        application.get("rollback_id") == manifest.get("rollback_id"),
        application.get("baseline_sha256") == manifest.get("baseline_sha256") == record["proposal"]["baseline"]["value"],
        application.get("applied_sha256") == manifest.get("applied_sha256"),
        application.get("original_mode") == manifest.get("original_mode"),
        application.get("applied_mode") == manifest.get("applied_mode"),
        manifest.get("proposal_binding") == _digest(record["proposal"]),
        manifest.get("exchange_staging_path") == expected_staging,
        application.get("exchange_staging_path") == expected_staging,
        manifest.get("retained_conflict_path") == expected_retained,
        application.get("planned_retained_conflict_path") == expected_retained,
        manifest.get("exchange_quarantine_path") == expected_quarantine,
        application.get("exchange_quarantine_path") == expected_quarantine,
        transaction.parent == _child_dir(local_root, "transactions"),
    )
    if not all(checks):
        raise ValueError("application transaction binding mismatch")
    rebuild_journal = _validate_journal(record, journal)
    backup_bytes, backup_mode = _read_regular_nofollow(expected_backup)
    if backup_mode != 0o600 or hashlib.sha256(backup_bytes).hexdigest() != manifest.get("baseline_sha256"):
        raise ValueError("backup hash mismatch")
    try:
        baseline_text = backup_bytes.decode("utf-8")
        expected_applied = baseline_text.replace(record["proposal"]["old_text"], record["proposal"]["new_text"], 1)
    except (UnicodeDecodeError, KeyError, TypeError) as exc:
        raise ValueError("application transaction binding mismatch") from exc
    if hashlib.sha256(expected_applied.encode("utf-8")).hexdigest() != manifest.get("applied_sha256"):
        raise ValueError("application transaction binding mismatch")
    phase = application["phase"]
    delivery = record["delivery_state"]
    pending_phases = {"prepared", "replaced", "validated_success", "validated_failure",
                      "rollback_failed", "restored_failure"}
    if phase in pending_phases and delivery not in {"pending", "asked"}:
        raise ValueError("transaction phase and durable state conflict")
    if phase == "manual_rollback_prepared" and delivery != "applied":
        raise ValueError("transaction phase and durable state conflict")
    if phase == "manual_target_restored" and delivery not in {"applied", "rolled_back"}:
        raise ValueError("transaction phase and durable state conflict")
    if phase == "state_written" and delivery != "applied":
        raise ValueError("transaction phase and durable state conflict")
    if phase == "rollback_state_written" and delivery != "rolled_back":
        raise ValueError("transaction phase and durable state conflict")
    if phase in {"report_bound", "report_written", "complete"} and delivery not in {"applied", "rolled_back"}:
        raise ValueError("transaction phase and durable state conflict")
    if phase in {"report_bound", "report_written", "complete"}:
        expected_status = "applied" if delivery == "applied" else "rolled_back"
        report_value = application.get("report_value")
        if (not isinstance(report_value, dict) or report_value.get("status") != expected_status
                or application.get("report_sha256") != _digest(report_value)):
            raise ValueError("transaction report and durable state conflict")
    if phase == "conflict":
        report_value = application.get("report_value")
        expected_report = _artifact_path(local_root, "applied-reports", record["dedup_key"])
        retained_path_value = application.get("retained_conflict_path")
        if (delivery not in {"pending", "asked"}
                or not isinstance(application.get("conflict_sha256"), str)
                or not isinstance(application.get("conflict_mode"), int)
                or not isinstance(report_value, dict)
                or report_value.get("status") != "target_conflict"
                or application.get("report_path") != str(expected_report)
                or application.get("report_sha256") != _digest(report_value)):
            raise ValueError("transaction conflict record is invalid")
        if retained_path_value is not None:
            retained_path = Path(retained_path_value)
            retained_bytes, retained_artifact_mode = _read_regular_nofollow(retained_path)
            expected_retained = transaction / "retained-conflict"
            if (retained_path != expected_retained
                    or retained_artifact_mode != 0o600
                    or hashlib.sha256(retained_bytes).hexdigest() != application.get("retained_conflict_sha256")
                    or report_value.get("retained_conflict_path") != retained_path_value
                    or report_value.get("retained_conflict_sha256") != application.get("retained_conflict_sha256")
                    or report_value.get("retained_conflict_mode") != application.get("retained_conflict_mode")):
                raise ValueError("transaction retained conflict artifact is invalid")
    if rebuild_journal:
        _write_journal(
            local_root, journal_path, application["manifest_sha256"], application["phase"], record=record,
        )
    return application, manifest, journal_path, expected_backup, backup_bytes


def _application_report(application: dict[str, Any], status: str) -> dict[str, Any]:
    return {
        "status": status, "rollback_id": application["rollback_id"], "backup": application["backup"],
        "baseline_sha256": application["baseline_sha256"], "applied_sha256": application["applied_sha256"],
        "original_mode": application["original_mode"], "applied_mode": application["applied_mode"],
        "manifest_sha256": application["manifest_sha256"],
        "validation_passed": application.get("validation_passed"),
        "validation": application.get("validation", []),
        "rollback_succeeded": application.get("rollback_succeeded"),
    }


def _mark_target_conflict(local_root: str | Path, state_path: Path, record: dict[str, Any],
                          journal_path: Path, content: bytes, mode: int, detail: str,
                          retained_content: bytes | None = None, retained_mode: int | None = None) -> dict[str, Any]:
    """Persist a blocked conflict without replacing the unknown pathname bytes."""
    application = record["application"]
    retained_updates: dict[str, Any] = {}
    if retained_content is not None:
        transaction, _manifest, _journal, _backup = _transaction_paths(local_root, application["rollback_id"])
        retained_path = transaction / "retained-conflict"
        _atomic_bytes(retained_path, retained_content, 0o600)
        retained_updates = {
            "retained_conflict_path": str(retained_path),
            "retained_conflict_sha256": hashlib.sha256(retained_content).hexdigest(),
            "retained_conflict_mode": retained_mode,
        }
    report_path = _write_report(local_root, record, {
        **_application_report(application, "target_conflict"),
        "reason": "target_conflict", "detail": detail,
        "conflict_sha256": hashlib.sha256(content).hexdigest(), "conflict_mode": mode,
        **retained_updates,
    })
    report_value = _read_json(report_path)
    _set_phase(
        local_root, state_path, record, journal_path, "conflict",
        conflict_sha256=hashlib.sha256(content).hexdigest(), conflict_mode=mode,
        conflict_detail=detail, conflict_detected_at=POLICY.now_iso(),
        report_path=str(report_path), report_value=report_value, report_sha256=_digest(report_value),
        **retained_updates,
    )
    return {
        "status": "blocked", "reason": "target_conflict", "dedup_key": record["dedup_key"],
        "report_path": str(report_path), "rollback_id": application["rollback_id"],
    }


def _rename_noreplace(source: Path, destination: Path) -> bool:
    """Atomically move one directory entry without replacing the destination."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    source_directory = os.open(source.parent, flags)
    destination_directory = os.open(destination.parent, flags)
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        source_bytes = os.fsencode(source.name)
        destination_bytes = os.fsencode(destination.name)
        if hasattr(libc, "renameatx_np"):
            operation = libc.renameatx_np
            operation.argtypes = [
                ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
            ]
            operation.restype = ctypes.c_int
            result = operation(
                source_directory, source_bytes,
                destination_directory, destination_bytes,
                0x00000004,  # RENAME_EXCL
            )
        elif hasattr(libc, "renameat2"):
            operation = libc.renameat2
            operation.argtypes = [
                ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
            ]
            operation.restype = ctypes.c_int
            result = operation(
                source_directory, source_bytes,
                destination_directory, destination_bytes,
                0x00000001,  # RENAME_NOREPLACE
            )
        else:
            return False
        if result != 0:
            return False
        os.fsync(source_directory)
        if destination_directory != source_directory:
            os.fsync(destination_directory)
        return True
    finally:
        os.close(destination_directory)
        os.close(source_directory)


def _cleanup_exchange_staging(staging_path: Path, quarantine_path: Path) -> Path:
    """Quarantine the current entry atomically, or leave it publicly reachable.

    There is deliberately no unlink fallback. If another writer replaces the
    public entry before the rename, its entry is what moves to quarantine. If
    it replaces the name after the rename, that newer entry remains public. A
    collision, cross-device move, unsupported syscall, or fsync error likewise
    leaves at least one pathname for every entry involved.
    """
    try:
        moved = _rename_noreplace(staging_path, quarantine_path)
    except OSError:
        moved = False
    if moved or (not staging_path.exists() and not staging_path.is_symlink()
                 and (quarantine_path.exists() or quarantine_path.is_symlink())):
        return quarantine_path
    return staging_path


def _recover_interrupted_exchange(local_root: str | Path, state_path: Path,
                                  record: dict[str, Any], journal_path: Path,
                                  detail: str) -> dict[str, Any]:
    """Bind both exchange entries before any staging pathname can be removed."""
    application = record["application"]
    target = Path(record["proposal"]["target"])
    staging_path = Path(application["exchange_staging_path"])
    quarantine_path = Path(application["exchange_quarantine_path"])
    retained_source = _cleanup_exchange_staging(staging_path, quarantine_path)
    target_content, target_mode = _read_regular_nofollow(target)
    try:
        retained_content, retained_mode = _read_regular_nofollow(retained_source)
    except (OSError, ValueError):
        retained_content, retained_mode = None, None
        detail = f"{detail}; non-regular or concurrently moved staging entry retained at {retained_source}"
    result = _mark_target_conflict(
        local_root, state_path, record, journal_path,
        target_content, target_mode, detail, retained_content, retained_mode,
    )
    return result


def _bind_and_write_report(local_root: str | Path, state_path: Path, record: dict[str, Any],
                           journal_path: Path, status: str) -> Path:
    application = record["application"]
    path = _write_report(local_root, record, _application_report(application, status))
    value = _read_json(path)
    _set_phase(local_root, state_path, record, journal_path, "report_bound",
               report_path=str(path), report_value=value, report_sha256=_digest(value))
    _set_phase(local_root, state_path, record, journal_path, "report_written")
    return path


def _verify_or_recreate_report(local_root: str | Path, record: dict[str, Any]) -> Path:
    application = record["application"]
    expected = _artifact_path(local_root, "applied-reports", record["dedup_key"])
    value = application.get("report_value")
    if (application.get("report_path") != str(expected) or not isinstance(value, dict)
            or application.get("report_sha256") != _digest(value)):
        raise ValueError("invalid bound application report")
    if expected.is_symlink():
        raise ValueError("application report is a symlink")
    if not expected.exists():
        atomic_private_json(expected, value, local_root)
    elif _digest(_read_json(expected)) != application["report_sha256"]:
        raise ValueError("application report binding mismatch")
    return expected


def _recover_locked(local_root: str | Path, state_path: Path, record: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(record.get("application"), dict):
        _recover_question_resolution(local_root, record, state_path)
        return None
    application, manifest, journal_path, _backup, backup_bytes = _load_bound_transaction(local_root, record)
    phase = application["phase"]
    if phase == "complete":
        target = Path(manifest["target"])
        expected_hash = (manifest["applied_sha256"] if record["delivery_state"] == "applied"
                         else manifest["baseline_sha256"])
        expected_mode = (manifest["applied_mode"] if record["delivery_state"] == "applied"
                         else manifest["original_mode"])
        target_bytes, target_mode = _read_regular_nofollow(target)
        if hashlib.sha256(target_bytes).hexdigest() != expected_hash or target_mode != expected_mode:
            raise ValueError("complete transaction target conflict")
        _recover_question_resolution(local_root, record, state_path)
        _verify_or_recreate_report(local_root, record)
        if _artifact_path(local_root, "questions", record["dedup_key"]).exists():
            _write_question(local_root, record)
        return None
    target = Path(manifest["target"])
    try:
        target_bytes, target_mode = _read_regular_nofollow(target)
        target_hash = hashlib.sha256(target_bytes).hexdigest()
    except (OSError, ValueError):
        target_bytes, target_mode, target_hash = b"", -1, None
    applied_hash = manifest["applied_sha256"]
    baseline_hash = manifest["baseline_sha256"]

    if phase == "prepared":
        staging_path = Path(application["exchange_staging_path"])
        if staging_path.exists() or staging_path.is_symlink():
            # Move whatever currently owns the public staging name without
            # overwriting private state. It may no longer be our candidate.
            if target_hash == baseline_hash and target_mode == manifest["original_mode"]:
                _cleanup_exchange_staging(
                    staging_path, Path(application["exchange_quarantine_path"]),
                )
            else:
                return _recover_interrupted_exchange(
                    local_root, state_path, record, journal_path,
                    "interrupted atomic exchange retained both pathname entries",
                )

    if phase == "conflict":
        if target_hash == baseline_hash and target_mode == manifest["original_mode"]:
            _set_phase(
                local_root, state_path, record, journal_path, "restored_failure",
                validation_passed=False,
                validation=[{"name": "owner_resolution", "passed": False,
                             "output": "owner restored approved baseline after target conflict"}],
                rollback_succeeded=True,
            )
            phase = "restored_failure"
        else:
            _verify_or_recreate_report(local_root, record)
            return {
                "status": "blocked", "reason": "target_conflict", "dedup_key": record["dedup_key"],
                "report_path": application["report_path"], "rollback_id": application["rollback_id"],
                "conflict_changed": (
                    target_hash != application["conflict_sha256"] or target_mode != application["conflict_mode"]
                ),
            }
    if phase in {"prepared", "replaced", "rollback_failed"}:
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            return _mark_target_conflict(
                local_root, state_path, record, journal_path, target_bytes, target_mode,
                "unexpected target content during transaction recovery",
            )
        recovery_validation = [{
            "name": "crash_recovery", "passed": False, "output": "interrupted before durable validation",
        }]
        _set_phase(local_root, state_path, record, journal_path, "restored_failure",
                   validation_passed=False, validation=recovery_validation, rollback_succeeded=True)
        phase = "restored_failure"
    elif phase == "validated_failure":
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            return _mark_target_conflict(
                local_root, state_path, record, journal_path, target_bytes, target_mode,
                "unexpected target content during validation rollback",
            )
        _set_phase(local_root, state_path, record, journal_path, "restored_failure", rollback_succeeded=True)
        phase = "restored_failure"
    elif phase in {"manual_rollback_prepared", "manual_target_restored"}:
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            raise ValueError("transaction recovery target conflict")
        if phase == "manual_rollback_prepared":
            _set_phase(local_root, state_path, record, journal_path, "manual_target_restored",
                       rollback_succeeded=True, rolled_back_at=POLICY.now_iso())
            phase = "manual_target_restored"

    if phase == "validated_success":
        if target_hash != applied_hash or stat.S_IMODE(target.stat().st_mode) != manifest["applied_mode"]:
            return _mark_target_conflict(
                local_root, state_path, record, journal_path, target_bytes, target_mode,
                "target diverged after atomic replacement",
            )
        if record["delivery_state"] in {"pending", "asked"}:
            _append_state(record, "applied", state_path)
        elif record["delivery_state"] != "applied":
            raise ValueError("validated transaction state conflict")
        _set_phase(local_root, state_path, record, journal_path, "state_written")
        phase = "state_written"
    if phase == "restored_failure":
        if record["delivery_state"] in {"pending", "asked"}:
            _append_state(record, "rolled_back", state_path)
        elif record["delivery_state"] != "rolled_back":
            raise ValueError("restored transaction state conflict")
        _set_phase(local_root, state_path, record, journal_path, "rollback_state_written")
        phase = "rollback_state_written"
    if phase == "manual_target_restored":
        if record["delivery_state"] == "applied":
            _append_state(record, "rolled_back", state_path)
        elif record["delivery_state"] != "rolled_back":
            raise ValueError("manual rollback state conflict")
        _set_phase(local_root, state_path, record, journal_path, "rollback_state_written")
        phase = "rollback_state_written"
    if phase in {"state_written", "rollback_state_written"}:
        status = "applied" if phase == "state_written" else "rolled_back"
        report_path = _bind_and_write_report(local_root, state_path, record, journal_path, status)
        phase = "report_written"
    if phase == "report_bound":
        report_path = _verify_or_recreate_report(local_root, record)
        _set_phase(local_root, state_path, record, journal_path, "report_written")
        phase = "report_written"
    if phase == "report_written":
        report_path = _verify_or_recreate_report(local_root, record)
        _set_phase(local_root, state_path, record, journal_path, "complete")
        if _artifact_path(local_root, "questions", record["dedup_key"]).exists():
            _write_question(local_root, record)
        return {"status": record["delivery_state"], "dedup_key": record["dedup_key"],
                "report_path": str(report_path),
                "rollback_id": application["rollback_id"], "recovered": True}
    raise ValueError(f"unknown transaction phase: {phase}")


def _execute_locked(local_root: str | Path, canonical_root: str | Path, path: Path,
                    record: dict[str, Any], validation_runner: ValidationRunner) -> dict[str, Any]:
    target = Path(record["proposal"]["target"]).expanduser().resolve()
    with _target_transaction(local_root, target):
        return _execute_target_locked(local_root, canonical_root, path, record, validation_runner)


def _execute_target_locked(local_root: str | Path, canonical_root: str | Path, path: Path,
                           record: dict[str, Any], validation_runner: ValidationRunner) -> dict[str, Any]:
    recovered = _recover_locked(local_root, path, record)
    if recovered is not None:
        return recovered
    current = record["delivery_state"]
    if current == "applied":
        return {"status": "no_op", "reason": "already_applied", "dedup_key": record["dedup_key"]}
    if current not in {"pending", "asked"}:
        return {"status": "no_op", "reason": f"already_{current}", "dedup_key": record["dedup_key"]}
    if current == "pending" and record["decision"] != "auto_apply":
        return {"status": "blocked", "reasons": ["approval_required"], "dedup_key": record["dedup_key"]}
    reasons = _execution_reasons(record, canonical_root)
    if reasons:
        report_path = _write_report(local_root, record, {"status": "blocked", "reasons": reasons, "validation_passed": False})
        return {"status": "blocked", "reasons": reasons, "dedup_key": record["dedup_key"], "report_path": str(report_path)}

    proposal = record["proposal"]
    target = Path(proposal["target"]).expanduser().resolve()
    original, original_mode = _read_regular_nofollow(target)
    if (hashlib.sha256(original).hexdigest() != proposal["baseline"]["value"]
            or original_mode != stat.S_IMODE(target.stat().st_mode)):
        return {"status": "blocked", "reasons": ["baseline_mismatch"], "dedup_key": record["dedup_key"]}
    original_text = original.decode("utf-8")
    if original_text.count(proposal["old_text"]) != 1:
        return {"status": "blocked", "reasons": ["replacement_shape_mismatch"],
                "dedup_key": record["dedup_key"]}
    changed = original_text.replace(proposal["old_text"], proposal["new_text"], 1).encode("utf-8")
    applied_mode = original_mode
    rollback_id = f"{POLICY.now_iso().replace(':', '').replace('+', '-')}-{uuid.uuid4().hex[:8]}"
    transaction, manifest_path, journal_path, backup = _transaction_paths(local_root, rollback_id)
    exchange_staging = target.parent / f".{target.name}.exchange-{rollback_id}"
    retained_conflict = transaction / "retained-conflict"
    exchange_quarantine = transaction / "exchange-quarantine"
    _atomic_bytes(backup, original, 0o600)
    manifest = {
        "schema": "self-harness-mutation-transaction/v2", "rollback_id": rollback_id,
        "dedup_key": record["dedup_key"], "proposal_id": record["proposal_id"],
        "proposal_binding": _digest(proposal), "target": str(target), "backup": str(backup),
        "baseline_sha256": hashlib.sha256(original).hexdigest(),
        "applied_sha256": hashlib.sha256(changed).hexdigest(),
        "original_mode": original_mode, "applied_mode": applied_mode, "created_at": POLICY.now_iso(),
        "exchange_staging_path": str(exchange_staging),
        "retained_conflict_path": str(retained_conflict),
        "exchange_quarantine_path": str(exchange_quarantine),
    }
    manifest_sha256 = _digest(manifest)
    atomic_private_json(manifest_path, manifest, local_root)
    record["application"] = {
        "rollback_id": rollback_id, "backup": str(backup), "manifest_sha256": manifest_sha256,
        "baseline_sha256": manifest["baseline_sha256"], "applied_sha256": manifest["applied_sha256"],
        "original_mode": original_mode, "applied_mode": applied_mode,
        "validation_passed": None, "rollback_succeeded": None,
        "exchange_staging_path": str(exchange_staging),
        "planned_retained_conflict_path": str(retained_conflict),
        "exchange_quarantine_path": str(exchange_quarantine),
        "phase": "prepared", "phase_history": ["prepared"],
    }
    _write_journal(local_root, journal_path, manifest_sha256, "prepared", record=record)
    POLICY.atomic_json(path, record)
    try:
        _atomic_compare_exchange(
            target, original, changed, applied_mode, exchange_staging, exchange_quarantine,
        )
    except TargetConflictError as exc:
        result = _mark_target_conflict(
            local_root, path, record, journal_path, exc.content, exc.mode, exc.detail,
            exc.retained_content, exc.retained_mode,
        )
        if exc.staging_path is not None:
            _cleanup_exchange_staging(exc.staging_path, exchange_quarantine)
        return result
    except ExchangeInterruptedError as exc:
        return _recover_interrupted_exchange(
            local_root, path, record, journal_path, exc.detail,
        )
    replaced_bytes, replaced_mode = _read_regular_nofollow(target)
    if replaced_bytes != changed or replaced_mode != applied_mode:
        return _mark_target_conflict(
            local_root, path, record, journal_path, replaced_bytes, replaced_mode,
            "target diverged immediately after atomic replacement",
        )
    _set_phase(local_root, path, record, journal_path, "replaced")
    try:
        validation_passed, evidence = validation_runner(target, proposal)
    except Exception as exc:
        validation_passed, evidence = False, [{"name": "validation_runner", "passed": False, "output": str(exc)}]
    _set_phase(local_root, path, record, journal_path,
               "validated_success" if validation_passed else "validated_failure",
               validation_passed=bool(validation_passed), validation=evidence)
    try:
        recovered = _recover_locked(local_root, path, record)
        if recovered is None:
            raise RuntimeError("transaction recovery did not reach a terminal result")
        return recovered
    except Exception as exc:
        # Leave the journal recoverable. Report the immediate failure without claiming application.
        if not validation_passed:
            _set_phase(local_root, path, record, journal_path, "rollback_failed",
                       rollback_succeeded=False, rollback_error=str(exc))
            report_path = _write_report(local_root, record, {
                **_application_report(record["application"], "rollback_failed"), "rollback_error": str(exc),
            })
            return {"status": "rollback_failed", "dedup_key": record["dedup_key"],
                    "report_path": str(report_path), "rollback_id": rollback_id}
        raise


def _recover_by_key(local_root: str | Path, dedup_key: str) -> dict[str, Any] | None:
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            return None
        target = Path(record["proposal"]["target"]).expanduser().resolve()
        with _target_transaction(local_root, target):
            return _recover_locked(local_root, path, record)


def process(proposal_path: str | Path, canonical_root: str | Path, local_root: str | Path,
            validation_runner: ValidationRunner) -> dict[str, Any]:
    _local_root(local_root)
    raw = POLICY.read_json(Path(proposal_path).expanduser().resolve())
    dedup_key = POLICY.classify_proposal(raw, canonical_root)["dedup_key"]
    recovered = _recover_by_key(local_root, dedup_key)
    if recovered is not None:
        return recovered
    decision = POLICY.process_proposal(proposal_path, canonical_root, local_root)
    dedup_key = decision["dedup_key"]
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        try:
            target = Path(record["proposal"]["target"]).expanduser().resolve()
            with _target_transaction(local_root, target):
                recovered = _recover_locked(local_root, path, record)
        except ValueError as exc:
            if "complete transaction target conflict" in str(exc):
                reason = "rollback_conflict"
            else:
                reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
            return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
        if recovered is not None:
            return recovered
        if decision["decision"] == "no_op" and record["delivery_state"] not in {"pending", "asked"}:
            return {"status": "no_op", **decision}
        if record["decision"] == "ask":
            if record["delivery_state"] == "pending":
                record["question_created_at"] = POLICY.now_iso()
                _append_state(record, "asked", path)
            elif not isinstance(record.get("question_created_at"), str) or not record["question_created_at"]:
                record["question_created_at"] = POLICY.now_iso()
                POLICY.atomic_json(path, record)
            question_path = _artifact_path(local_root, "questions", dedup_key)
            if question_path.exists() or question_path.is_symlink():
                _validate_open_question(local_root, record)
            question = _write_question(local_root, record)
            return {"status": "asked", "dedup_key": dedup_key, "question_path": str(question),
                    "risk_reasons": record["risk_reasons"]}
        return _execute_locked(local_root, canonical_root, path, record, validation_runner)


def respond(local_root: str | Path, dedup_key: str, response: str, canonical_root: str | Path,
            validation_runner: ValidationRunner) -> dict[str, Any]:
    _local_root(local_root)
    if response not in {"apply", "observe", "reject"}:
        raise ValueError(f"unknown proposal response: {response}")
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        target = Path(record["proposal"]["target"]).expanduser().resolve()
        with _target_transaction(local_root, target):
            recovered = _recover_locked(local_root, path, record)
        if recovered is not None:
            return recovered
        current = record["delivery_state"]
        if current != "asked":
            return {"status": "no_op", "reason": f"already_{current}", "dedup_key": dedup_key}
        if response == "apply":
            _validate_open_question(local_root, record)
            return _execute_locked(local_root, canonical_root, path, record, validation_runner)
        new_state = "observed" if response == "observe" else "rejected"
        _validate_open_question(local_root, record)
        _prepare_question_resolution(record, path, response)
        _recover_question_resolution(local_root, record, path)
        return {"status": new_state, "dedup_key": dedup_key}


def rollback_application(local_root: str | Path, dedup_key: str) -> dict[str, Any]:
    _local_root(local_root)
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        target = Path(record["proposal"]["target"]).expanduser().resolve()
        with _target_transaction(local_root, target):
            return _rollback_locked(local_root, path, record)


def _rollback_locked(local_root: str | Path, path: Path, record: dict[str, Any]) -> dict[str, Any]:
    dedup_key = record["dedup_key"]
    try:
        recovered = _recover_locked(local_root, path, record)
    except ValueError as exc:
        if "complete transaction target conflict" in str(exc):
            reason = "rollback_conflict"
        else:
            reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
        return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
    if recovered is not None and recovered["status"] != "applied":
        return recovered
    if record["delivery_state"] == "rolled_back":
        return {"status": "no_op", "reason": "already_rolled_back", "dedup_key": dedup_key}
    if record["delivery_state"] != "applied":
        return {"status": "blocked", "reason": "not_applied", "dedup_key": dedup_key}
    try:
        application, manifest, journal_path, backup, backup_bytes = _load_bound_transaction(local_root, record)
    except ValueError as exc:
        reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
        return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
    target = Path(manifest["target"])
    if (not target.is_file() or POLICY.sha256_file(target) != manifest["applied_sha256"]
            or stat.S_IMODE(target.stat().st_mode) != manifest["applied_mode"]):
        return {"status": "blocked", "reason": "rollback_conflict", "dedup_key": dedup_key}
    _set_phase(local_root, path, record, journal_path, "manual_rollback_prepared")
    try:
        restore_backup(backup, target, manifest["original_mode"], backup_bytes)
        _set_phase(local_root, path, record, journal_path, "manual_target_restored",
                   rollback_succeeded=True, rolled_back_at=POLICY.now_iso())
        result = _recover_locked(local_root, path, record)
        if result is None:
            raise RuntimeError("rollback recovery did not reach a terminal result")
        return result
    except Exception as exc:
        report_path = _write_report(local_root, record, {
            **_application_report(application, "rollback_failed"), "rollback_succeeded": False,
            "rollback_error": str(exc),
        })
        return {"status": "rollback_failed", "reason": str(exc), "dedup_key": dedup_key,
                "report_path": str(report_path)}
