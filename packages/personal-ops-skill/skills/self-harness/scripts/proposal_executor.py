#!/usr/bin/env python3
"""Transactional execution for classified self-harness proposals."""

from __future__ import annotations

import importlib.util
import json
import os
import tempfile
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
    "missing_evidence",
    "malformed_evidence",
    "malformed_evidence_count",
    "malformed_evidence_ids",
    "malformed_evidence_rationale",
    "inconsistent_evidence_count",
}


def _private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def _local_root(path: str | Path) -> Path:
    return _private_dir(Path(path).expanduser().resolve())


def atomic_private_json(path: Path, value: Any) -> None:
    _private_dir(path.parent)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.tmp-", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _atomic_bytes(path: Path, content: bytes, mode: int) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.tmp-", dir=path.parent)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def restore_backup(backup: Path, target: Path, mode: int) -> None:
    _atomic_bytes(target, backup.read_bytes(), mode)


def _artifact_path(local_root: str | Path, kind: str, dedup_key: str) -> Path:
    root = _local_root(local_root)
    return root / kind / f"{dedup_key}.json"


def _append_state(record: dict[str, Any], new_state: str, path: Path) -> None:
    current = record["delivery_state"]
    failed_attempt = record.get("application")
    restored_failed_attempt = (
        new_state == "rolled_back"
        and current in {"pending", "asked"}
        and isinstance(failed_attempt, dict)
        and failed_attempt.get("validation_passed") is False
        and failed_attempt.get("rollback_succeeded") is True
    )
    if new_state not in POLICY.TRANSITIONS.get(current, set()) and not restored_failed_attempt:
        raise ValueError(f"invalid proposal transition: {current} -> {new_state}")
    record["delivery_state"] = new_state
    record["updated_at"] = POLICY.now_iso()
    record["history"] = list(record["history"]) + [
        {
            "state": new_state,
            "at": record["updated_at"],
            "evidence_key": record["evidence_key"],
        }
    ]
    POLICY.atomic_json(path, record)


def _execution_reasons(record: dict[str, Any], canonical_root: str | Path) -> list[str]:
    proposal = dict(record["proposal"])
    proposal["risk_reasons"] = []
    classified = POLICY.classify_proposal(proposal, canonical_root)
    return sorted(set(classified["risk_reasons"]) - EXECUTION_IGNORABLE_REASONS)


def _write_question(local_root: str | Path, record: dict[str, Any]) -> Path:
    path = _artifact_path(local_root, "questions", record["dedup_key"])
    artifact = {
        "schema": "self-harness-question/v1",
        "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"],
        "target": record["proposal"]["target"],
        "change_type": record["proposal"]["change_type"],
        "old_text": record["proposal"]["old_text"],
        "new_text": record["proposal"]["new_text"],
        "risk_reasons": record["risk_reasons"],
        "created_at": POLICY.now_iso(),
        "resolution": None,
    }
    atomic_private_json(path, artifact)
    return path


def _resolve_question(local_root: str | Path, dedup_key: str, resolution: str) -> None:
    path = _artifact_path(local_root, "questions", dedup_key)
    if not path.is_file():
        return
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        artifact = {}
    if not isinstance(artifact, dict):
        artifact = {}
    artifact["resolution"] = resolution
    artifact["resolved_at"] = POLICY.now_iso()
    atomic_private_json(path, artifact)


def _write_report(local_root: str | Path, record: dict[str, Any], report: dict[str, Any]) -> Path:
    path = _artifact_path(local_root, "applied-reports", record["dedup_key"])
    value = {
        "schema": "self-harness-application-report/v1",
        "dedup_key": record["dedup_key"],
        "proposal_id": record["proposal_id"],
        "target": record["proposal"]["target"],
        "reported_at": POLICY.now_iso(),
        **report,
    }
    atomic_private_json(path, value)
    return path


def _execute_locked(
    local_root: str | Path,
    canonical_root: str | Path,
    path: Path,
    record: dict[str, Any],
    validation_runner: ValidationRunner,
) -> dict[str, Any]:
    current = record["delivery_state"]
    if current == "applied":
        return {"status": "no_op", "reason": "already_applied", "dedup_key": record["dedup_key"]}
    if current not in {"pending", "asked"}:
        return {"status": "no_op", "reason": f"already_{current}", "dedup_key": record["dedup_key"]}
    if current == "pending" and record["decision"] != "auto_apply":
        return {"status": "blocked", "reasons": ["approval_required"], "dedup_key": record["dedup_key"]}

    reasons = _execution_reasons(record, canonical_root)
    if reasons:
        report_path = _write_report(
            local_root,
            record,
            {"status": "blocked", "reasons": reasons, "validation_passed": False},
        )
        return {
            "status": "blocked",
            "reasons": reasons,
            "dedup_key": record["dedup_key"],
            "report_path": str(report_path),
        }

    proposal = record["proposal"]
    target = Path(proposal["target"]).expanduser().resolve()
    original = target.read_bytes()
    original_text = original.decode("utf-8")
    changed = original_text.replace(proposal["old_text"], proposal["new_text"], 1).encode("utf-8")
    mode = target.stat().st_mode & 0o777
    rollback_id = f"{POLICY.now_iso().replace(':', '').replace('+', '-')}-{uuid.uuid4().hex[:8]}"
    local = _local_root(local_root)
    _private_dir(local / "transactions")
    transaction = _private_dir(local / "transactions" / rollback_id)
    backup = transaction / "backup"
    _atomic_bytes(backup, original, 0o600)
    manifest = {
        "schema": "self-harness-mutation-transaction/v1",
        "rollback_id": rollback_id,
        "dedup_key": record["dedup_key"],
        "target": str(target),
        "backup": str(backup),
        "baseline_sha256": POLICY.sha256_text(original_text),
        "created_at": POLICY.now_iso(),
    }
    atomic_private_json(transaction / "manifest.json", manifest)
    _atomic_bytes(target, changed, mode)
    try:
        validation_passed, evidence = validation_runner(target, proposal)
    except Exception as exc:
        validation_passed, evidence = False, [{"name": "validation_runner", "passed": False, "output": str(exc)}]

    if not validation_passed:
        try:
            if POLICY.sha256_file(backup) != manifest["baseline_sha256"]:
                raise ValueError("backup hash mismatch")
            restore_backup(backup, target, mode)
        except Exception as exc:
            report_path = _write_report(
                local_root,
                record,
                {
                    "status": "rollback_failed",
                    "rollback_id": rollback_id,
                    "backup": str(backup),
                    "applied_sha256": POLICY.sha256_file(target),
                    "validation_passed": False,
                    "validation": evidence,
                    "rollback_succeeded": False,
                    "rollback_error": str(exc),
                },
            )
            return {
                "status": "rollback_failed",
                "dedup_key": record["dedup_key"],
                "report_path": str(report_path),
                "rollback_id": rollback_id,
            }
        record["application"] = {
            "rollback_id": rollback_id,
            "backup": str(backup),
            "baseline_sha256": manifest["baseline_sha256"],
            "attempted_sha256": POLICY.sha256_text(changed.decode("utf-8")),
            "validation_passed": False,
            "rollback_succeeded": True,
        }
        _append_state(record, "rolled_back", path)
        report_path = _write_report(
            local_root,
            record,
            {
                "status": "rolled_back",
                "rollback_id": rollback_id,
                "backup": str(backup),
                "validation_passed": False,
                "validation": evidence,
                "rollback_succeeded": True,
            },
        )
        _resolve_question(local_root, record["dedup_key"], "rolled_back")
        return {
            "status": "rolled_back",
            "dedup_key": record["dedup_key"],
            "report_path": str(report_path),
            "rollback_id": rollback_id,
        }

    applied_sha256 = POLICY.sha256_file(target)
    record["application"] = {
        "rollback_id": rollback_id,
        "backup": str(backup),
        "baseline_sha256": manifest["baseline_sha256"],
        "applied_sha256": applied_sha256,
        "validation_passed": True,
        "validation": evidence,
    }
    _append_state(record, "applied", path)
    report_path = _write_report(
        local_root,
        record,
        {
            "status": "applied",
            "rollback_id": rollback_id,
            "backup": str(backup),
            "baseline_sha256": manifest["baseline_sha256"],
            "applied_sha256": applied_sha256,
            "validation_passed": True,
            "validation": evidence,
            "rollback_succeeded": None,
        },
    )
    _resolve_question(local_root, record["dedup_key"], "applied")
    return {
        "status": "applied",
        "dedup_key": record["dedup_key"],
        "report_path": str(report_path),
        "rollback_id": rollback_id,
    }


def process(
    proposal_path: str | Path,
    canonical_root: str | Path,
    local_root: str | Path,
    validation_runner: ValidationRunner,
) -> dict[str, Any]:
    _local_root(local_root)
    decision = POLICY.process_proposal(proposal_path, canonical_root, local_root)
    dedup_key = decision["dedup_key"]
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        if decision["decision"] == "no_op" and record["delivery_state"] not in {"pending", "asked"}:
            return {"status": "no_op", **decision}
        if record["decision"] == "ask":
            if record["delivery_state"] == "pending":
                _append_state(record, "asked", path)
            question = _write_question(local_root, record)
            return {
                "status": "asked",
                "dedup_key": dedup_key,
                "question_path": str(question),
                "risk_reasons": record["risk_reasons"],
            }
        return _execute_locked(local_root, canonical_root, path, record, validation_runner)


def respond(
    local_root: str | Path,
    dedup_key: str,
    response: str,
    canonical_root: str | Path,
    validation_runner: ValidationRunner,
) -> dict[str, Any]:
    _local_root(local_root)
    if response not in {"apply", "observe", "reject"}:
        raise ValueError(f"unknown proposal response: {response}")
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        current = record["delivery_state"]
        if current != "asked":
            return {"status": "no_op", "reason": f"already_{current}", "dedup_key": dedup_key}
        if response == "apply":
            return _execute_locked(local_root, canonical_root, path, record, validation_runner)
        new_state = "observed" if response == "observe" else "rejected"
        _append_state(record, new_state, path)
        _resolve_question(local_root, dedup_key, new_state)
        return {"status": new_state, "dedup_key": dedup_key}


def rollback_application(local_root: str | Path, dedup_key: str) -> dict[str, Any]:
    _local_root(local_root)
    with POLICY._state_transaction(local_root, dedup_key) as path:
        record = POLICY._load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        if record["delivery_state"] == "rolled_back":
            return {"status": "no_op", "reason": "already_rolled_back", "dedup_key": dedup_key}
        if record["delivery_state"] != "applied":
            return {"status": "blocked", "reason": "not_applied", "dedup_key": dedup_key}
        application = record.get("application")
        if not isinstance(application, dict):
            return {"status": "blocked", "reason": "missing_application_record", "dedup_key": dedup_key}
        target = Path(record["proposal"]["target"]).expanduser().resolve()
        if not target.is_file() or POLICY.sha256_file(target) != application.get("applied_sha256"):
            return {"status": "blocked", "reason": "rollback_conflict", "dedup_key": dedup_key}
        backup = Path(str(application.get("backup", ""))).expanduser().resolve()
        if not backup.is_file():
            return {"status": "blocked", "reason": "missing_backup", "dedup_key": dedup_key}
        if POLICY.sha256_file(backup) != application.get("baseline_sha256"):
            return {"status": "blocked", "reason": "backup_hash_mismatch", "dedup_key": dedup_key}
        try:
            restore_backup(backup, target, target.stat().st_mode & 0o777)
        except Exception as exc:
            report_path = _write_report(
                local_root,
                record,
                {
                    "status": "rollback_failed",
                    "rollback_id": application.get("rollback_id"),
                    "backup": str(backup),
                    "validation_passed": True,
                    "rollback_succeeded": False,
                    "rollback_error": str(exc),
                },
            )
            return {
                "status": "rollback_failed",
                "reason": str(exc),
                "dedup_key": dedup_key,
                "report_path": str(report_path),
            }
        application["rollback_succeeded"] = True
        application["rolled_back_at"] = POLICY.now_iso()
        _append_state(record, "rolled_back", path)
        report_path = _write_report(
            local_root,
            record,
            {
                "status": "rolled_back",
                "rollback_id": application.get("rollback_id"),
                "backup": str(backup),
                "validation_passed": True,
                "rollback_succeeded": True,
            },
        )
        return {"status": "rolled_back", "dedup_key": dedup_key, "report_path": str(report_path)}
