#!/usr/bin/env python3
"""Crash-recoverable execution for classified self-harness proposals."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import uuid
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
        raw.mkdir(parents=True, mode=0o700, exist_ok=True)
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
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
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
    artifact = {
        "schema": "self-harness-question/v1", "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"], "target": record["proposal"]["target"],
        "change_type": record["proposal"]["change_type"], "old_text": record["proposal"]["old_text"],
        "new_text": record["proposal"]["new_text"], "risk_reasons": record["risk_reasons"],
        "created_at": POLICY.now_iso(), "resolution": None, "resolution_phase": "open",
    }
    atomic_private_json(path, artifact, local_root)
    return path


def _resolve_question(local_root: str | Path, dedup_key: str, resolution: str) -> None:
    path = _artifact_path(local_root, "questions", dedup_key)
    if not path.is_file():
        return
    artifact = _read_json(path)
    artifact["resolution"] = resolution
    artifact["resolved_at"] = POLICY.now_iso()
    artifact["resolution_phase"] = "complete"
    atomic_private_json(path, artifact, local_root)


def _prepare_question_resolution(local_root: str | Path, dedup_key: str, resolution: str) -> None:
    path = _artifact_path(local_root, "questions", dedup_key)
    artifact = _read_json(path)
    artifact["pending_resolution"] = resolution
    artifact["resolution_phase"] = "prepared"
    atomic_private_json(path, artifact, local_root)


def _recover_question_resolution(local_root: str | Path, record: dict[str, Any], state_path: Path) -> None:
    path = _artifact_path(local_root, "questions", record["dedup_key"])
    if not path.is_file():
        return
    artifact = _read_json(path)
    if artifact.get("resolution_phase") != "prepared":
        return
    resolution = artifact.get("pending_resolution")
    desired = {"observe": "observed", "reject": "rejected"}.get(resolution, resolution)
    if desired not in {"observed", "rejected", "applied", "rolled_back"}:
        raise ValueError("invalid pending question resolution")
    if record["delivery_state"] == "asked" and desired in {"observed", "rejected"}:
        _append_state(record, desired, state_path)
    if record["delivery_state"] != desired:
        raise ValueError("question resolution conflicts with durable state")
    _resolve_question(local_root, record["dedup_key"], desired)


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


def _write_journal(local_root: str | Path, journal_path: Path, manifest_sha256: str, phase: str, **extra: Any) -> None:
    atomic_private_json(journal_path, {
        "schema": "self-harness-mutation-journal/v1", "manifest_sha256": manifest_sha256,
        "phase": phase, "updated_at": POLICY.now_iso(), **extra,
    }, local_root)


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
        transaction.parent == _child_dir(local_root, "transactions"),
    )
    if not all(checks):
        raise ValueError("application transaction binding mismatch")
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


def _recover_locked(local_root: str | Path, state_path: Path, record: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(record.get("application"), dict):
        _recover_question_resolution(local_root, record, state_path)
        return None
    application, manifest, journal_path, _backup, backup_bytes = _load_bound_transaction(local_root, record)
    journal = _read_json(journal_path)
    phase = journal.get("phase")
    if phase == "complete":
        _recover_question_resolution(local_root, record, state_path)
        return None
    target = Path(manifest["target"])
    target_hash = POLICY.sha256_file(target) if target.is_file() else None
    applied_hash = manifest["applied_sha256"]
    baseline_hash = manifest["baseline_sha256"]

    if phase in {"prepared", "replaced", "rollback_failed"}:
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            raise ValueError("transaction recovery target conflict")
        application.update({"validation_passed": False, "validation": [{
            "name": "crash_recovery", "passed": False, "output": "interrupted before durable validation",
        }], "rollback_succeeded": True})
        _write_journal(local_root, journal_path, application["manifest_sha256"], "restored_failure")
        phase = "restored_failure"
    elif phase == "validated_failure":
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            raise ValueError("transaction recovery target conflict")
        application["rollback_succeeded"] = True
        _write_journal(local_root, journal_path, application["manifest_sha256"], "restored_failure")
        phase = "restored_failure"
    elif phase in {"manual_rollback_prepared", "manual_target_restored"}:
        if target_hash == applied_hash:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
        elif target_hash != baseline_hash:
            raise ValueError("transaction recovery target conflict")
        application["rollback_succeeded"] = True
        application["rolled_back_at"] = POLICY.now_iso()
        _write_journal(local_root, journal_path, application["manifest_sha256"], "manual_target_restored")
        phase = "manual_target_restored"

    if phase == "validated_success":
        if target_hash != applied_hash or stat.S_IMODE(target.stat().st_mode) != manifest["applied_mode"]:
            raise ValueError("validated transaction target conflict")
        if record["delivery_state"] in {"pending", "asked"}:
            _append_state(record, "applied", state_path)
        elif record["delivery_state"] != "applied":
            raise ValueError("validated transaction state conflict")
        _write_journal(local_root, journal_path, application["manifest_sha256"], "state_written")
        phase = "state_written"
    if phase == "restored_failure":
        if record["delivery_state"] in {"pending", "asked"}:
            _append_state(record, "rolled_back", state_path)
        elif record["delivery_state"] != "rolled_back":
            raise ValueError("restored transaction state conflict")
        _write_journal(local_root, journal_path, application["manifest_sha256"], "rollback_state_written")
        phase = "rollback_state_written"
    if phase == "manual_target_restored":
        if record["delivery_state"] == "applied":
            _append_state(record, "rolled_back", state_path)
        elif record["delivery_state"] != "rolled_back":
            raise ValueError("manual rollback state conflict")
        _write_journal(local_root, journal_path, application["manifest_sha256"], "rollback_state_written")
        phase = "rollback_state_written"
    if phase in {"state_written", "rollback_state_written"}:
        status = "applied" if phase == "state_written" else "rolled_back"
        report_path = _write_report(local_root, record, _application_report(application, status))
        _write_journal(local_root, journal_path, application["manifest_sha256"], "report_written", report_path=str(report_path))
        phase = "report_written"
    if phase == "report_written":
        _resolve_question(local_root, record["dedup_key"], record["delivery_state"])
        _write_journal(local_root, journal_path, application["manifest_sha256"], "complete")
        return {"status": record["delivery_state"], "dedup_key": record["dedup_key"],
                "report_path": str(_artifact_path(local_root, "applied-reports", record["dedup_key"])),
                "rollback_id": application["rollback_id"], "recovered": True}
    raise ValueError(f"unknown transaction phase: {phase}")


def _execute_locked(local_root: str | Path, canonical_root: str | Path, path: Path,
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
    original_text = original.decode("utf-8")
    changed = original_text.replace(proposal["old_text"], proposal["new_text"], 1).encode("utf-8")
    applied_mode = original_mode
    rollback_id = f"{POLICY.now_iso().replace(':', '').replace('+', '-')}-{uuid.uuid4().hex[:8]}"
    _transaction, manifest_path, journal_path, backup = _transaction_paths(local_root, rollback_id)
    _atomic_bytes(backup, original, 0o600)
    manifest = {
        "schema": "self-harness-mutation-transaction/v2", "rollback_id": rollback_id,
        "dedup_key": record["dedup_key"], "proposal_id": record["proposal_id"],
        "proposal_binding": _digest(proposal), "target": str(target), "backup": str(backup),
        "baseline_sha256": hashlib.sha256(original).hexdigest(),
        "applied_sha256": hashlib.sha256(changed).hexdigest(),
        "original_mode": original_mode, "applied_mode": applied_mode, "created_at": POLICY.now_iso(),
    }
    manifest_sha256 = _digest(manifest)
    atomic_private_json(manifest_path, manifest, local_root)
    _write_journal(local_root, journal_path, manifest_sha256, "prepared")
    record["application"] = {
        "rollback_id": rollback_id, "backup": str(backup), "manifest_sha256": manifest_sha256,
        "baseline_sha256": manifest["baseline_sha256"], "applied_sha256": manifest["applied_sha256"],
        "original_mode": original_mode, "applied_mode": applied_mode,
        "validation_passed": None, "rollback_succeeded": None,
    }
    POLICY.atomic_json(path, record)
    _atomic_bytes(target, changed, applied_mode)
    _write_journal(local_root, journal_path, manifest_sha256, "replaced")
    try:
        validation_passed, evidence = validation_runner(target, proposal)
    except Exception as exc:
        validation_passed, evidence = False, [{"name": "validation_runner", "passed": False, "output": str(exc)}]
    record["application"]["validation_passed"] = bool(validation_passed)
    record["application"]["validation"] = evidence
    POLICY.atomic_json(path, record)
    _write_journal(local_root, journal_path, manifest_sha256,
                   "validated_success" if validation_passed else "validated_failure", validation=evidence)
    try:
        recovered = _recover_locked(local_root, path, record)
        if recovered is None:
            raise RuntimeError("transaction recovery did not reach a terminal result")
        return recovered
    except Exception as exc:
        # Leave the journal recoverable. Report the immediate failure without claiming application.
        if not validation_passed:
            record["application"]["rollback_succeeded"] = False
            POLICY.atomic_json(path, record)
            _write_journal(local_root, journal_path, manifest_sha256, "rollback_failed", error=str(exc))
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
            recovered = _recover_locked(local_root, path, record)
        except ValueError as exc:
            reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
            return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
        if recovered is not None:
            return recovered
        if decision["decision"] == "no_op" and record["delivery_state"] not in {"pending", "asked"}:
            return {"status": "no_op", **decision}
        if record["decision"] == "ask":
            if record["delivery_state"] == "pending":
                _append_state(record, "asked", path)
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
        recovered = _recover_locked(local_root, path, record)
        if recovered is not None:
            return recovered
        current = record["delivery_state"]
        if current != "asked":
            return {"status": "no_op", "reason": f"already_{current}", "dedup_key": dedup_key}
        if response == "apply":
            return _execute_locked(local_root, canonical_root, path, record, validation_runner)
        new_state = "observed" if response == "observe" else "rejected"
        _prepare_question_resolution(local_root, dedup_key, new_state)
        _append_state(record, new_state, path)
        _resolve_question(local_root, dedup_key, new_state)
        return {"status": new_state, "dedup_key": dedup_key}


def rollback_application(local_root: str | Path, dedup_key: str) -> dict[str, Any]:
    _local_root(local_root)
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        try:
            recovered = _recover_locked(local_root, path, record)
        except ValueError as exc:
            reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
            return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
        if recovered is not None and recovered["status"] != "applied":
            return recovered
        if record["delivery_state"] == "rolled_back":
            return {"status": "no_op", "reason": "already_rolled_back", "dedup_key": dedup_key}
        if record["delivery_state"] != "applied":
            return {"status": "blocked", "reason": "not_applied", "dedup_key": dedup_key}
        try:
            application, manifest, journal_path, _backup, backup_bytes = _load_bound_transaction(local_root, record)
        except ValueError as exc:
            reason = "backup_hash_mismatch" if "backup hash" in str(exc) else "invalid_application_transaction"
            return {"status": "blocked", "reason": reason, "dedup_key": dedup_key}
        target = Path(manifest["target"])
        if (not target.is_file() or POLICY.sha256_file(target) != manifest["applied_sha256"]
                or stat.S_IMODE(target.stat().st_mode) != manifest["applied_mode"]):
            return {"status": "blocked", "reason": "rollback_conflict", "dedup_key": dedup_key}
        _write_journal(local_root, journal_path, application["manifest_sha256"], "manual_rollback_prepared")
        try:
            restore_backup(_backup, target, manifest["original_mode"], backup_bytes)
            _write_journal(local_root, journal_path, application["manifest_sha256"], "manual_target_restored")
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
