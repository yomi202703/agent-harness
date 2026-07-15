#!/usr/bin/env python3
"""Fail-closed proposal classification and durable delivery state."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any


SCHEMA_PROPOSAL = "self-harness-proposal/v2"
SUPPORTED_PROPOSAL_SCHEMAS = {"self-harness-proposal/v1", SCHEMA_PROPOSAL}
ALLOWLISTED_ACTIONS = {"replace_text"}
ALLOWLISTED_CHANGE_TYPES = {"skill_trigger_description"}
REQUIRED_VALIDATION = {"golden_replay", "skill_validate", "package_tests"}
DELIVERY_STATES = {"pending", "asked", "applied", "observed", "rejected", "rolled_back"}
TRANSITIONS = {
    "pending": {"asked", "applied"},
    "asked": {"applied", "observed", "rejected"},
    "applied": {"rolled_back"},
    "observed": set(),
    "rejected": set(),
    "rolled_back": set(),
}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def normalize_proposal(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the v2 view of a proposal without trusting missing legacy fields."""
    normalization_risks: set[str] = set()
    source_schema = raw.get("schema")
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
        risk_reason = raw.get("risk_reason")
        risk_reasons = [str(risk_reason)] if risk_reason else []
    elif any(not isinstance(item, str) for item in risk_reasons):
        normalization_risks.add("malformed_risk_reasons")
    category = str(raw.get("category") or "")
    action = raw.get("action")
    if not action and raw.get("old_text") is not None and raw.get("new_text") is not None:
        action = "replace_text"
    change_type = raw.get("change_type")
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
    normalized_evidence_ids = sorted({str(item) for item in evidence_ids if item})
    if "malformed_evidence_count" not in normalization_risks and evidence_count != len(normalized_evidence_ids):
        normalization_risks.add("inconsistent_evidence_count")
    raw_delivery_state = raw.get("delivery_state", raw.get("status"))
    if isinstance(raw_delivery_state, str) and raw_delivery_state in DELIVERY_STATES:
        delivery_state = str(raw_delivery_state)
    elif source_schema == "self-harness-proposal/v1" and raw_delivery_state in (None, "", "proposed"):
        delivery_state = "pending"
    elif raw_delivery_state in (None, ""):
        delivery_state = "pending"
    else:
        normalization_risks.add("unknown_delivery_state")
        delivery_state = "pending"
    return {
        "schema": SCHEMA_PROPOSAL,
        "source_schema": str(source_schema or ""),
        "normalization_risks": sorted(normalization_risks),
        "id": str(raw.get("id") or ""),
        "created_at": str(raw.get("created_at") or ""),
        "skill": str(raw.get("skill") or ""),
        "target": str(raw.get("target") or ""),
        "action": str(action or ""),
        "change_type": str(change_type or ""),
        "old_text": str(raw.get("old_text") or ""),
        "new_text": str(raw.get("new_text") or ""),
        "evidence": {
            "count": evidence_count,
            "ids": normalized_evidence_ids,
            "rationale": str(evidence.get("rationale") or ""),
        },
        "baseline": {
            "algorithm": str(baseline.get("algorithm") or ""),
            "value": str(baseline.get("value") or ""),
        },
        "validation": sorted({str(item) for item in validation if item}),
        "risk_reasons": sorted({str(item) for item in risk_reasons if item}),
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
        target_text = target.read_text(encoding="utf-8")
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


def state_path(local_root: str | Path, dedup_key: str) -> Path:
    return Path(local_root).expanduser().resolve() / "proposal-state" / f"{dedup_key}.json"


def process_proposal(
    proposal_path: str | Path,
    canonical_root: str | Path,
    local_root: str | Path,
) -> dict[str, Any]:
    """Persist one policy decision and make repeated processing idempotent."""
    raw = read_json(Path(proposal_path).expanduser().resolve())
    classified = classify_proposal(raw, canonical_root)
    path = state_path(local_root, classified["dedup_key"])
    source_state = classified["delivery_state"]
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
    prior = read_json(path)
    if prior:
        prior_state = prior.get("delivery_state")
        prior_evidence = (prior.get("proposal") or {}).get("evidence") or {}
        prior_ids = {str(item) for item in prior_evidence.get("ids", []) if item}
        current_ids = set(classified["proposal"]["evidence"]["ids"])
        has_new_evidence = bool(current_ids - prior_ids)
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

    history.append({"state": "pending", "at": now_iso(), "evidence_key": classified["evidence_key"]})
    record = {
        "schema": "self-harness-proposal-state/v1",
        "dedup_key": classified["dedup_key"],
        "evidence_key": classified["evidence_key"],
        "proposal_id": classified["proposal"]["id"],
        "proposal": classified["proposal"],
        "decision": classified["decision"],
        "risk_reasons": classified["risk_reasons"],
        "delivery_state": "pending",
        "history": history,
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
    path = state_path(local_root, dedup_key)
    record = read_json(path)
    if not record:
        raise ValueError(f"unknown proposal state: {dedup_key}")
    current = str(record.get("delivery_state") or "")
    if new_state not in DELIVERY_STATES or new_state not in TRANSITIONS.get(current, set()):
        raise ValueError(f"invalid proposal transition: {current} -> {new_state}")
    record["delivery_state"] = new_state
    record["updated_at"] = now_iso()
    history = list(record.get("history") or [])
    history.append({"state": new_state, "at": record["updated_at"], "evidence_key": record.get("evidence_key", "")})
    record["history"] = history
    atomic_json(path, record)
    return record
