#!/usr/bin/env python3
"""Fail-closed proposal classification and durable delivery state."""

from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any


SCHEMA_PROPOSAL = "self-harness-proposal/v2"
SUPPORTED_PROPOSAL_SCHEMAS = {"self-harness-proposal/v1", SCHEMA_PROPOSAL}
ALLOWLISTED_ACTIONS = {"replace_text"}
ALLOWLISTED_CHANGE_TYPES = {"skill_trigger_description"}
REQUIRED_VALIDATION = {"golden_replay", "skill_validate", "package_tests"}
DELIVERY_STATES = {"pending", "asked", "applied", "observed", "rejected", "rolled_back"}
STATE_SCHEMA = "self-harness-proposal-state/v1"
DEDUP_KEY_PATTERN = re.compile(r"[0-9a-f]{64}")
TRANSITIONS = {
    "pending": {"asked", "applied"},
    "asked": {"applied", "observed", "rejected"},
    "applied": {"rolled_back"},
    "observed": set(),
    "rejected": set(),
    "rolled_back": set(),
}
HISTORY_TRANSITIONS = {
    **TRANSITIONS,
    "pending": TRANSITIONS["pending"] | {"rolled_back"},
    "asked": TRANSITIONS["asked"] | {"rolled_back"},
    "observed": {"pending"},
    "rejected": {"pending"},
}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    """Replace JSON atomically without unlinking a mutable temp pathname."""
    missing = []
    cursor = path.parent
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
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    parent_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)
    # Never unlink ``temporary`` by pathname. After replace or failure another
    # writer may own that name; a failed owned temp is intentionally retained.


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _string_scalar(
    source: dict[str, Any],
    key: str,
    normalization_risks: set[str],
    risk: str | None = None,
) -> str:
    value = source.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        normalization_risks.add(risk or f"malformed_{key}")
        return ""
    return value


def _string_list(
    source: dict[str, Any],
    key: str,
    normalization_risks: set[str],
    risk: str,
) -> list[str]:
    value = source.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        normalization_risks.add(risk)
        value = value if isinstance(value, list) else []
    return sorted({item for item in value if isinstance(item, str) and item})


def normalize_proposal(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the v2 view of a proposal without trusting missing legacy fields."""
    normalization_risks: set[str] = set()
    source_schema = _string_scalar(raw, "schema", normalization_risks, "malformed_schema")
    if source_schema not in SUPPORTED_PROPOSAL_SCHEMAS:
        normalization_risks.add("unknown_schema")
    raw_evidence = raw.get("evidence")
    if "evidence" in raw and not isinstance(raw_evidence, dict):
        normalization_risks.add("malformed_evidence")
    evidence = raw_evidence if isinstance(raw_evidence, dict) else {
        "count": raw.get("evidence_count", 0),
        "ids": raw.get("evidence_ids", []),
        "rationale": raw.get("rationale", ""),
    }
    raw_baseline = raw.get("baseline")
    if "baseline" in raw and not isinstance(raw_baseline, dict):
        normalization_risks.add("malformed_baseline")
    baseline = raw_baseline if isinstance(raw_baseline, dict) else {
        "algorithm": "sha256",
        "value": raw.get("baseline_sha256", ""),
    }
    raw_predicted = raw.get("predicted_impact")
    if "predicted_impact" in raw and not isinstance(raw_predicted, dict):
        normalization_risks.add("malformed_predicted_impact")
    predicted = raw_predicted if isinstance(raw_predicted, dict) else {}
    validation = raw.get("validation")
    if not isinstance(validation, list):
        if "validation" in raw:
            normalization_risks.add("malformed_validation")
        validation = []
    elif any(not isinstance(item, str) for item in validation):
        normalization_risks.add("malformed_validation")
    risk_reasons = raw.get("risk_reasons")
    if not isinstance(risk_reasons, list):
        if "risk_reasons" in raw:
            normalization_risks.add("malformed_risk_reasons")
        risk_reason = _string_scalar(raw, "risk_reason", normalization_risks)
        risk_reasons = [risk_reason] if risk_reason else []
    elif any(not isinstance(item, str) for item in risk_reasons):
        normalization_risks.add("malformed_risk_reasons")
        risk_reasons = [item for item in risk_reasons if isinstance(item, str)]
    category = _string_scalar(raw, "category", normalization_risks)
    action = _string_scalar(raw, "action", normalization_risks)
    if not action and raw.get("old_text") is not None and raw.get("new_text") is not None:
        action = "replace_text"
    change_type = _string_scalar(raw, "change_type", normalization_risks)
    if not change_type and category == "trigger":
        change_type = "skill_trigger_description"
    evidence_ids = evidence.get("ids", [])
    if not isinstance(evidence_ids, list):
        normalization_risks.add("malformed_evidence_ids")
        evidence_ids = []
    elif any(not isinstance(item, str) for item in evidence_ids):
        normalization_risks.add("malformed_evidence_ids")
    evidence_count = evidence.get("count")
    if type(evidence_count) is not int or evidence_count < 0:
        normalization_risks.add("malformed_evidence_count")
        evidence_count = 0
    normalized_evidence_ids = sorted({item for item in evidence_ids if isinstance(item, str) and item})
    if "malformed_evidence_count" not in normalization_risks and evidence_count != len(normalized_evidence_ids):
        normalization_risks.add("inconsistent_evidence_count")
    if "delivery_state" in raw:
        raw_delivery_state = raw.get("delivery_state")
        if raw_delivery_state is not None and not isinstance(raw_delivery_state, str):
            normalization_risks.add("malformed_delivery_state")
    else:
        raw_delivery_state = raw.get("status")
        if raw_delivery_state is not None and not isinstance(raw_delivery_state, str):
            normalization_risks.add("malformed_status")
    if isinstance(raw_delivery_state, str) and raw_delivery_state in DELIVERY_STATES:
        delivery_state = str(raw_delivery_state)
    elif source_schema == "self-harness-proposal/v1" and raw_delivery_state in (None, "", "proposed"):
        delivery_state = "pending"
    elif raw_delivery_state in (None, ""):
        delivery_state = "pending"
    else:
        normalization_risks.add("unknown_delivery_state")
        delivery_state = "pending"
    proposal_id = _string_scalar(raw, "id", normalization_risks)
    created_at = _string_scalar(raw, "created_at", normalization_risks)
    skill = _string_scalar(raw, "skill", normalization_risks)
    target = _string_scalar(raw, "target", normalization_risks)
    old_text = _string_scalar(raw, "old_text", normalization_risks)
    new_text = _string_scalar(raw, "new_text", normalization_risks)
    rationale = _string_scalar(evidence, "rationale", normalization_risks, "malformed_evidence_rationale")
    baseline_algorithm = _string_scalar(
        baseline, "algorithm", normalization_risks, "malformed_baseline_algorithm"
    )
    baseline_value = _string_scalar(baseline, "value", normalization_risks, "malformed_baseline_value")
    predicted_expected_fixes = _string_list(
        predicted, "expected_fixes", normalization_risks, "malformed_predicted_expected_fixes"
    )
    predicted_at_risk = _string_list(
        predicted, "at_risk_regressions", normalization_risks, "malformed_predicted_at_risk_regressions"
    )
    predicted_rationale = _string_scalar(
        predicted, "rationale", normalization_risks, "malformed_predicted_rationale"
    )
    return {
        "schema": SCHEMA_PROPOSAL,
        "source_schema": source_schema,
        "normalization_risks": sorted(normalization_risks),
        "id": proposal_id,
        "created_at": created_at,
        "skill": skill,
        "target": target,
        "action": action,
        "change_type": change_type,
        "old_text": old_text,
        "new_text": new_text,
        "evidence": {
            "count": evidence_count,
            "ids": normalized_evidence_ids,
            "rationale": rationale,
        },
        "baseline": {
            "algorithm": baseline_algorithm,
            "value": baseline_value,
        },
        "predicted_impact": {
            "expected_fixes": predicted_expected_fixes,
            "at_risk_regressions": predicted_at_risk,
            "rationale": predicted_rationale,
        },
        "validation": sorted({item for item in validation if isinstance(item, str) and item}),
        "risk_reasons": sorted({item for item in risk_reasons if isinstance(item, str) and item}),
        "delivery_state": delivery_state,
    }


def _resolved_target(target: str, canonical_root: str | Path) -> Path:
    root = Path(canonical_root).expanduser().resolve()
    path = Path(target).expanduser()
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def proposal_dedup_key(proposal: dict[str, Any], canonical_root: str | Path | None = None) -> str:
    normalized = normalize_proposal(proposal)
    target = normalized["target"]
    if canonical_root is not None and target:
        target = str(_resolved_target(target, canonical_root))
    elif target and Path(target).expanduser().is_absolute():
        target = str(Path(target).expanduser().resolve())
    identity = {
        "target": target,
        "action": normalized["action"],
        "change_type": normalized["change_type"],
        "old_text": normalized["old_text"],
        "new_text": normalized["new_text"],
    }
    return sha256_text(json.dumps(identity, ensure_ascii=False, sort_keys=True))


def evidence_key(proposal: dict[str, Any]) -> str:
    evidence = normalize_proposal(proposal)["evidence"]
    identity = {"ids": evidence["ids"]}
    return sha256_text(json.dumps(identity, ensure_ascii=False, sort_keys=True))


def classification_key(proposal: dict[str, Any], decision: str, risk_reasons: list[str]) -> str:
    identity = {
        "proposal": proposal,
        "decision": decision,
        "risk_reasons": risk_reasons,
    }
    return sha256_text(json.dumps(identity, ensure_ascii=False, sort_keys=True))


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _target_is_dirty(target: Path, canonical_root: Path) -> bool | None:
    try:
        relative = target.relative_to(canonical_root)
    except ValueError:
        return None
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--", str(relative)],
        cwd=canonical_root,
        text=True,
        capture_output=True,
    )
    if proc.returncode:
        return None
    return bool(proc.stdout.strip())


def _target_is_tracked(target: Path, canonical_root: Path) -> bool | None:
    try:
        relative = target.relative_to(canonical_root)
    except ValueError:
        return None
    proc = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", str(relative)],
        cwd=canonical_root,
        text=True,
        capture_output=True,
    )
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    return None


def _manifest_skill(target: Path, canonical_root: Path) -> str | None:
    try:
        relative = target.relative_to(canonical_root)
    except ValueError:
        return None
    if len(relative.parts) != 3 or relative.parts[0] != "skills" or relative.parts[2] != "SKILL.md":
        return None
    return relative.parts[1]


def _frontmatter_description_line(text: str) -> str:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    try:
        closing = next(index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---")
    except StopIteration:
        return ""
    descriptions = [line for line in lines[1:closing] if line.startswith("description: ")]
    return descriptions[0] if len(descriptions) == 1 and descriptions[0] != "description: " else ""


def _is_description_replacement(old_text: str, new_text: str, target_text: str) -> bool:
    if old_text != _frontmatter_description_line(target_text):
        return False
    if "\n" in new_text or "\r" in new_text:
        return False
    return new_text == _frontmatter_description_line(f"---\n{new_text}\n---\n")


def classify_proposal(raw: dict[str, Any], canonical_root: str | Path) -> dict[str, Any]:
    """Classify without applying. Anything outside the narrow allowlist asks."""
    proposal = normalize_proposal(raw)
    root = Path(canonical_root).expanduser().resolve()
    target = _resolved_target(proposal["target"], root) if proposal["target"] else root
    reasons = set(proposal["risk_reasons"]) | set(proposal["normalization_risks"])
    manifest_skill = _manifest_skill(target, root)

    if not proposal["target"]:
        reasons.add("missing_target")
    elif not _inside(target, root / "skills"):
        reasons.add("unmanaged_target")
    if manifest_skill is None:
        reasons.add("target_not_skill_manifest")
    elif proposal["skill"] != manifest_skill:
        reasons.add("skill_target_mismatch")
    if proposal["action"] not in ALLOWLISTED_ACTIONS:
        reasons.add("unknown_action")
    if proposal["change_type"] not in ALLOWLISTED_CHANGE_TYPES:
        reasons.add("unknown_change_type")
    if not proposal["evidence"]["ids"] or not proposal["evidence"]["rationale"]:
        reasons.add("missing_evidence")
    if proposal["baseline"]["algorithm"] != "sha256" or not proposal["baseline"]["value"]:
        reasons.add("missing_baseline")
    if not REQUIRED_VALIDATION.issubset(set(proposal["validation"])):
        reasons.add("missing_validation")
    if not target.is_file():
        reasons.add("missing_target_file")
    else:
        tracked = _target_is_tracked(target, root)
        if tracked is False:
            reasons.add("untracked_target")
        elif tracked is None:
            reasons.add("tracked_state_unknown")
        try:
            target_text = target.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            reasons.add("unreadable_target")
        else:
            if proposal["baseline"]["value"] and sha256_file(target) != proposal["baseline"]["value"]:
                reasons.add("baseline_mismatch")
            if not proposal["old_text"] or target_text.count(proposal["old_text"]) != 1:
                reasons.add("replacement_not_unique")
            if not _is_description_replacement(proposal["old_text"], proposal["new_text"], target_text):
                reasons.add("replacement_not_description")
        dirty = _target_is_dirty(target, root)
        if dirty is True:
            reasons.add("dirty_target")
        elif dirty is None:
            reasons.add("dirty_state_unknown")

    ordered = sorted(reasons)
    return {
        "decision": "ask" if ordered else "auto_apply",
        "risk_reasons": ordered,
        "proposal": proposal,
        "dedup_key": proposal_dedup_key(proposal, root),
        "evidence_key": evidence_key(proposal),
        "delivery_state": proposal["delivery_state"],
    }


def verify_prediction(predicted_impact: dict[str, Any], observed: dict[str, Any]) -> dict[str, Any]:
    """Grade a stamped prediction against a later observation and return a verdict.

    Closes the falsifiable-contract loop for a proposal: the edit named which
    cases it expected to fix and which it flagged at risk of regression; a fresh
    replay reports which cases now pass or fail. The verdict weights regressions
    above fixes (any observed regression reverts, even when fixes landed), the
    conservative asymmetry of the reference mechanism (agentic harness
    engineering, arXiv 2604.25850 verify_manifest.py). Pure and side-effect free;
    recording the verdict is a separate, explicit step.

    ``observed`` carries the outcome of grading the prediction's named cases:
    ``passed`` and ``failed`` are id lists from a fresh replay. Ids outside the
    prediction are ignored.
    """
    normalized = normalize_proposal({"predicted_impact": predicted_impact})["predicted_impact"]
    expected = set(normalized["expected_fixes"])
    at_risk = set(normalized["at_risk_regressions"])
    passed = {item for item in observed.get("passed", []) if isinstance(item, str)}
    failed = {item for item in observed.get("failed", []) if isinstance(item, str)}
    expected_fixes_verified = expected & passed
    unverified_expected_fixes = expected - passed - failed
    still_failing = expected & failed
    regressions_observed = at_risk & failed
    false_regression_predictions = at_risk & passed
    if regressions_observed:
        verdict = "revert"
    elif false_regression_predictions and not expected_fixes_verified:
        verdict = "revert"
    elif expected_fixes_verified and not regressions_observed:
        verdict = "keep"
    else:
        verdict = "partial"
    return {
        "verdict": verdict,
        "expected_fixes_verified": sorted(expected_fixes_verified),
        "still_failing": sorted(still_failing),
        "unverified_expected_fixes": sorted(unverified_expected_fixes),
        "regressions_observed": sorted(regressions_observed),
        "false_regression_predictions": sorted(false_regression_predictions),
    }


def state_path(local_root: str | Path, dedup_key: str) -> Path:
    if DEDUP_KEY_PATTERN.fullmatch(dedup_key) is None:
        raise ValueError(f"invalid proposal dedup key: {dedup_key}")
    root = Path(local_root).expanduser().resolve()
    state_root = (root / "proposal-state").resolve()
    path = (state_root / f"{dedup_key}.json").resolve()
    if path.parent != state_root or not _inside(path, root):
        raise ValueError(f"proposal state path escapes local root: {dedup_key}")
    return path


@contextmanager
def _state_transaction(local_root: str | Path, dedup_key: str):
    """Serialize one proposal key across processes while its state is inspected and changed."""
    path = state_path(local_root, dedup_key)
    lock_path = path.with_suffix(".lock")
    parent_created = not lock_path.parent.exists()
    lock_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if parent_created:
        parent_fd = os.open(lock_path.parent.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = None
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as exc:
        raise ValueError(f"proposal state lock failed: {dedup_key}") from exc
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield path
    finally:
        if descriptor is not None:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)


def _load_state(path: Path, expected_dedup_key: str) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid proposal state: {path}") from exc
    if not isinstance(value, dict) or value.get("schema") != STATE_SCHEMA:
        raise ValueError(f"invalid proposal state schema: {path}")
    if value.get("dedup_key") != expected_dedup_key:
        raise ValueError(f"state identity mismatch: {expected_dedup_key}")
    decision = value.get("decision")
    risk_reasons = value.get("risk_reasons")
    if (
        decision not in {"ask", "auto_apply"}
        or not isinstance(risk_reasons, list)
        or any(not isinstance(reason, str) or not reason for reason in risk_reasons)
        or risk_reasons != sorted(set(risk_reasons))
        or (decision == "auto_apply") != (not risk_reasons)
    ):
        raise ValueError(f"invalid proposal state decision: {path}")
    delivery_state = value.get("delivery_state")
    if not isinstance(delivery_state, str) or delivery_state not in DELIVERY_STATES:
        raise ValueError(f"invalid proposal state delivery state: {path}")
    proposal = value.get("proposal")
    if not isinstance(proposal, dict) or proposal_dedup_key(proposal) != expected_dedup_key:
        raise ValueError(f"state identity mismatch: {expected_dedup_key}")
    if value.get("classification_key") != classification_key(proposal, decision, risk_reasons):
        raise ValueError(f"invalid proposal state classification: {path}")
    current_evidence_key = value.get("evidence_key")
    if (
        not isinstance(current_evidence_key, str)
        or DEDUP_KEY_PATTERN.fullmatch(current_evidence_key) is None
        or evidence_key(proposal) != current_evidence_key
    ):
        raise ValueError(f"invalid proposal state history: {path}")
    evidence = proposal.get("evidence")
    evidence_ids = evidence.get("ids") if isinstance(evidence, dict) else None
    if not isinstance(evidence_ids, list) or any(not isinstance(item, str) for item in evidence_ids):
        raise ValueError(f"invalid proposal state evidence: {path}")
    history = value.get("history")
    if not isinstance(history, list) or not history:
        raise ValueError(f"invalid proposal state history: {path}")
    history_states: list[str] = []
    history_evidence_keys: list[str] = []
    for row in history:
        if not isinstance(row, dict):
            raise ValueError(f"invalid proposal state history: {path}")
        row_state = row.get("state")
        row_at = row.get("at")
        row_evidence_key = row.get("evidence_key")
        if (
            not isinstance(row_state, str)
            or row_state not in DELIVERY_STATES
            or not isinstance(row_at, str)
            or not row_at
            or not isinstance(row_evidence_key, str)
            or DEDUP_KEY_PATTERN.fullmatch(row_evidence_key) is None
        ):
            raise ValueError(f"invalid proposal state history: {path}")
        history_states.append(row_state)
        history_evidence_keys.append(row_evidence_key)
    if (
        history_states[0] != "pending"
        or history_states[-1] != delivery_state
        or history_evidence_keys[-1] != current_evidence_key
    ):
        raise ValueError(f"invalid proposal state history: {path}")
    if any(
        current not in HISTORY_TRANSITIONS.get(previous, set())
        for previous, current in zip(history_states, history_states[1:])
    ):
        raise ValueError(f"invalid proposal state history: {path}")
    restored_failed_attempt = any(
        previous in {"pending", "asked"} and current == "rolled_back"
        for previous, current in zip(history_states, history_states[1:])
    )
    application = value.get("application")
    if application is not None:
        if not isinstance(application, dict):
            raise ValueError(f"invalid proposal application: {path}")
        rollback_id = application.get("rollback_id")
        manifest_sha256 = application.get("manifest_sha256")
        if (
            not isinstance(rollback_id, str)
            or not rollback_id
            or "/" in rollback_id
            or rollback_id in {".", ".."}
            or not isinstance(manifest_sha256, str)
            or DEDUP_KEY_PATTERN.fullmatch(manifest_sha256) is None
        ):
            raise ValueError(f"invalid proposal application: {path}")
        application_phase = application.get("phase")
        application_history = application.get("phase_history")
        if (
            not isinstance(application_phase, str)
            or not isinstance(application_history, list)
            or not application_history
            or application_history[0] != "prepared"
            or application_history[-1] != application_phase
            or any(not isinstance(item, str) or not item for item in application_history)
        ):
            raise ValueError(f"invalid proposal application phase: {path}")
        local_root = path.parent.parent.resolve()
        transaction_root = (local_root / "transactions").resolve()
        raw_transaction = transaction_root / rollback_id
        transaction = raw_transaction.resolve()
        expected_backup = transaction / "backup"
        manifest_path = transaction / "manifest.json"
        journal_path = transaction / "journal.json"
        if (
            transaction.parent != transaction_root
            or not _inside(transaction, local_root)
            or raw_transaction.is_symlink()
            or not transaction.is_dir()
            or not manifest_path.is_file()
            or manifest_path.is_symlink()
            or not journal_path.is_file()
            or journal_path.is_symlink()
            or application.get("backup") != str(expected_backup)
        ):
            raise ValueError(f"invalid proposal application path: {path}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            journal = json.loads(journal_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid proposal application manifest: {path}") from exc
        if not isinstance(manifest, dict) or not isinstance(journal, dict):
            raise ValueError(f"invalid proposal application manifest: {path}")
        actual_manifest_sha256 = hashlib.sha256(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        expected_target = str(Path(proposal["target"]).expanduser().resolve())
        baseline = proposal.get("baseline")
        baseline_value = baseline.get("value") if isinstance(baseline, dict) else None
        scalar_fields = ("baseline_sha256", "applied_sha256")
        mode_fields = ("original_mode", "applied_mode")
        if (
            actual_manifest_sha256 != manifest_sha256
            or journal.get("manifest_sha256") != manifest_sha256
            or journal.get("schema") != "self-harness-mutation-journal/v2"
            or journal.get("dedup_key") != expected_dedup_key
            or journal.get("rollback_id") != rollback_id
            or journal.get("target") != proposal["target"]
            or journal.get("intent") != "mutation_recovery_only"
            or not isinstance(journal.get("phase"), str)
            or not isinstance(journal.get("phase_history"), list)
            or not journal.get("phase_history")
            or journal.get("phase_history")[-1] != journal.get("phase")
            or not isinstance(journal.get("state_binding"), str)
            or DEDUP_KEY_PATTERN.fullmatch(journal.get("state_binding", "")) is None
            or manifest.get("schema") != "self-harness-mutation-transaction/v2"
            or manifest.get("dedup_key") != expected_dedup_key
            or manifest.get("proposal_id") != value.get("proposal_id")
            or manifest.get("rollback_id") != rollback_id
            or manifest.get("target") != expected_target
            or manifest.get("backup") != str(expected_backup)
            or manifest.get("baseline_sha256") != baseline_value
            or any(application.get(field) != manifest.get(field) for field in scalar_fields + mode_fields)
            or any(not isinstance(manifest.get(field), int) or not 0 <= manifest[field] <= 0o777 for field in mode_fields)
        ):
            raise ValueError(f"invalid proposal application binding: {path}")
        proposal_binding = hashlib.sha256(
            json.dumps(proposal, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if manifest.get("proposal_binding") != proposal_binding:
            raise ValueError(f"invalid proposal application binding: {path}")
        if delivery_state == "applied" and application.get("validation_passed") is not True:
            raise ValueError(f"invalid proposal application state: {path}")
        if delivery_state == "rolled_back" and application.get("rollback_succeeded") is not True:
            raise ValueError(f"invalid proposal application state: {path}")
    if restored_failed_attempt and (
        not isinstance(application, dict)
        or application.get("validation_passed") is not False
        or application.get("rollback_succeeded") is not True
    ):
        raise ValueError(f"invalid proposal state rollback history: {path}")
    if decision != "auto_apply" and any(
        previous == "pending" and current == "applied"
        for previous, current in zip(history_states, history_states[1:])
    ):
        raise ValueError(f"invalid proposal state history: {path}")
    if any(
        previous_state in {"observed", "rejected"}
        and current_state == "pending"
        and previous_key == current_key
        for previous_state, current_state, previous_key, current_key in zip(
            history_states,
            history_states[1:],
            history_evidence_keys,
            history_evidence_keys[1:],
        )
    ):
        raise ValueError(f"invalid proposal state history: {path}")
    seen_ids = value.get("seen_evidence_ids")
    if seen_ids is None:
        seen_ids = evidence_ids
        value["seen_evidence_ids"] = sorted(set(evidence_ids))
    elif not isinstance(seen_ids, list) or any(not isinstance(item, str) for item in seen_ids):
        raise ValueError(f"invalid proposal state evidence history: {path}")
    if not set(evidence_ids).issubset(set(seen_ids)):
        raise ValueError(f"invalid proposal state evidence history: {path}")
    return value


def load_proposal_state(local_root: str | Path, dedup_key: str) -> dict[str, Any] | None:
    """Load and validate durable proposal state without mutating it."""
    return _load_state(state_path(local_root, dedup_key), dedup_key)


def process_proposal(
    proposal_path: str | Path,
    canonical_root: str | Path,
    local_root: str | Path,
) -> dict[str, Any]:
    """Persist one policy decision and make repeated processing idempotent."""
    raw = read_json(Path(proposal_path).expanduser().resolve())
    classified = classify_proposal(raw, canonical_root)
    source_state = classified["delivery_state"]
    path = state_path(local_root, classified["dedup_key"])
    if source_state != "pending":
        reasons = {
            "applied": "already_applied",
            "rolled_back": "already_rolled_back",
            "rejected": "rejected_without_new_evidence",
            "observed": "observed_without_new_evidence",
            "asked": "duplicate",
        }
        return {
            "decision": "no_op",
            "reason": reasons[source_state],
            "dedup_key": classified["dedup_key"],
            "delivery_state": source_state,
            "state_path": str(path),
        }
    with _state_transaction(local_root, classified["dedup_key"]) as path:
        prior = _load_state(path, classified["dedup_key"])
        current_ids = set(classified["proposal"]["evidence"]["ids"])
        if prior is not None:
            prior_state = prior.get("delivery_state")
            seen_ids = set(prior["seen_evidence_ids"])
            has_new_evidence = bool(current_ids - seen_ids)
            if prior_state in {"observed", "rejected"} and not has_new_evidence:
                reason = f"{prior_state}_without_new_evidence"
                return {
                    "decision": "no_op",
                    "reason": reason,
                    "dedup_key": classified["dedup_key"],
                    "delivery_state": prior.get("delivery_state"),
                    "state_path": str(path),
                }
            if prior_state not in {"observed", "rejected"}:
                return {
                    "decision": "no_op",
                    "reason": "duplicate",
                    "dedup_key": classified["dedup_key"],
                    "delivery_state": prior.get("delivery_state"),
                    "state_path": str(path),
                }
            history = list(prior.get("history") or [])
        else:
            history = []
            seen_ids = set()

        history.append({"state": "pending", "at": now_iso(), "evidence_key": classified["evidence_key"]})
        stored_proposal = dict(classified["proposal"])
        if stored_proposal["target"]:
            stored_proposal["target"] = str(
                _resolved_target(stored_proposal["target"], canonical_root)
            )
        record = {
            "schema": STATE_SCHEMA,
            "dedup_key": classified["dedup_key"],
            "evidence_key": classified["evidence_key"],
            "proposal_id": classified["proposal"]["id"],
            "proposal": stored_proposal,
            "decision": classified["decision"],
            "risk_reasons": classified["risk_reasons"],
            "classification_key": classification_key(
                stored_proposal, classified["decision"], classified["risk_reasons"]
            ),
            "delivery_state": "pending",
            "history": history,
            "seen_evidence_ids": sorted(seen_ids | current_ids),
            "updated_at": now_iso(),
        }
        atomic_json(path, record)
        return {
            "decision": record["decision"],
            "risk_reasons": record["risk_reasons"],
            "dedup_key": record["dedup_key"],
            "delivery_state": record["delivery_state"],
            "state_path": str(path),
        }


def transition_proposal(local_root: str | Path, dedup_key: str, new_state: str) -> dict[str, Any]:
    """Advance a persisted proposal through the explicit delivery state graph."""
    with _state_transaction(local_root, dedup_key) as path:
        record = _load_state(path, dedup_key)
        if record is None:
            raise ValueError(f"unknown proposal state: {dedup_key}")
        current = str(record.get("delivery_state") or "")
        direct_apply_is_allowed = current != "pending" or record["decision"] == "auto_apply"
        if (
            new_state not in DELIVERY_STATES
            or new_state not in TRANSITIONS.get(current, set())
            or (new_state == "applied" and not direct_apply_is_allowed)
        ):
            raise ValueError(f"invalid proposal transition: {current} -> {new_state}")
        record["delivery_state"] = new_state
        record["updated_at"] = now_iso()
        history = list(record.get("history") or [])
        history.append({"state": new_state, "at": record["updated_at"], "evidence_key": record.get("evidence_key", "")})
        record["history"] = history
        atomic_json(path, record)
        return record
