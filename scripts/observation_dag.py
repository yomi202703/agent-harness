"""Observation evidence DAG for a blind sweep, on top of evidence_state.RunState.

Phase 2 of `_dev/plan/rika-chan-parallel-blind-sweep.md`: fixes the shape of
what a run may record, as a standalone primitive with its own adversarial
fixtures. It knows nothing about rika-chan's passes; it knows only the
relational contract of honest observation:

- The stale-references lane runs first, covers the full inventory, and
  produces the catalog. Its hash binds every later node.
- Every later lane must claim exactly its planned file set, may not touch a
  file outside it, and must substantively assess every catalog entry.
- Every file in the inventory is disclosed as included, skipped-with-reason,
  failed, or unassigned. Unassigned and failed block synthesis.
- Synthesis conserves every finding occurrence into exactly one class
  (promoted or dismissed), and every implicated catalog entry into exactly
  one class's stale_refs. Nothing dropped, nothing duplicated, nothing
  invented.

A run that cannot satisfy the contract keeps its partial evidence (catalog and
reports stay on disk) and can never reach finalization, because synthesis
refuses to exist and finalization requires it.

Vocabulary rule, enforced mechanically: no catalog, report, or synthesis
payload may carry the word "clean". That verdict belongs to finalization
alone.
"""

from __future__ import annotations

import json
import re

from evidence_state import EvidenceError, RunState

STALE_LANE = "stale-references"
ASSESS_VERDICTS = ("implicated", "not_implicated")
DISPOSITIONS = ("promoted", "dismissed")

_CLEAN_WORD = re.compile(r"\bclean\b", re.I)


class ObservationError(EvidenceError):
    """Contract violation in the observation layer. Fail-closed, never repair."""


_PATH_KEYS = frozenset({"scanned", "unassigned", "path", "claimed_files"})


def _authored_text(obj):
    """Yield the authored string values of an observation payload, skipping the
    inventory paths the primitive itself injects. Paths are identified by their
    FIELD, never by content: `scanned`/`unassigned`/`claimed_files` (path lists),
    any `path` (an entry or occurrence path), a plan lane's file list, and the
    keys of `skipped`/`failed_files` (path -> reason). So a file literally named
    `clean`, or a vendored `.../command/clean.py`, is skipped as data, while an
    authored 'clean' verdict in an evidence line, a skip/failure reason, a lane
    name, an id, a finding, or a class label is still yielded and judged. Erring
    is one-directional: a path field forgotten here would be scanned (a false
    refusal, the fail-closed side), never admitted."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _PATH_KEYS:
                continue
            if k == "lanes" and isinstance(v, dict):
                yield from v.keys()            # lane names are authored; their file lists are paths
            elif k in ("skipped", "failed_files") and isinstance(v, dict):
                for reason in v.values():      # {path: reason}: reasons authored, keys are paths
                    yield from _authored_text(reason)
            else:
                yield from _authored_text(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from _authored_text(x)
    elif isinstance(obj, str):
        yield obj


def reject_clean(payload: dict, where: str) -> None:
    """The reserved-word guard: 'clean' is a verdict that belongs to finalization
    alone, so no catalog/report/synthesis payload may carry it in AUTHORED text.
    It scans only the authored fields (see `_authored_text`), not the inventory
    paths the primitive injects, because a vendored file whose path holds the
    word (setuptools' `.../command/clean.py`) is data, not a premature verdict.
    The exclusion is by field, not by value, so a file literally named `clean`
    cannot cancel an authored 'clean' the way a blob-wide substring strip would."""
    for s in _authored_text(payload):
        if _CLEAN_WORD.search(s):
            raise ObservationError(
                f"{where} may not use the word 'clean'; that verdict belongs to finalization only"
            )


_reject_clean = reject_clean


def inventory_files(run: RunState) -> list[str]:
    """Every non-directory object in the run's frozen snapshot."""
    entries = run.manifest()["entries"]
    return sorted(p for p, v in entries.items() if not v.startswith("dir:"))


def _catalog(run: RunState) -> dict:
    nodes = run.nodes("catalog")
    if "catalog" not in nodes:
        raise ObservationError("no catalog recorded; the stale-references lane runs first")
    return nodes["catalog"]["payload"]


def catalog_hash(entries: list[dict]) -> str:
    import hashlib

    blob = json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def record_catalog(run: RunState, entries: list[dict], plan: dict) -> str:
    """Record the stale-references lane's full-inventory catalog and the axis plan.

    `entries`: [{"id", "path", "evidence"}] from the stale-references sweep.
    `plan`: {"lanes": {lane_name: [files]}, "skipped": {file: reason}} for the
    later axes, derived from the repository skeleton. Disclosure is computed
    here and stored: a file no lane claims and no reason excuses is recorded
    as unassigned, visibly, and will block synthesis.
    """
    files = inventory_files(run)
    fileset = set(files)

    ids = [e.get("id") for e in entries]
    if len(ids) != len(set(ids)) or any(not i for i in ids):
        raise ObservationError("catalog entry ids must be unique and non-empty")
    for e in entries:
        if e.get("path") not in fileset:
            raise ObservationError(f"catalog entry {e.get('id')!r} names a path outside the inventory")
        if not str(e.get("evidence") or "").strip():
            raise ObservationError(f"catalog entry {e.get('id')!r} carries no evidence")

    lanes = plan.get("lanes") or {}
    skipped = plan.get("skipped") or {}
    if STALE_LANE in lanes:
        raise ObservationError(f"{STALE_LANE!r} is not a planned axis; it already ran over the full inventory")
    if not lanes:
        raise ObservationError("a plan with no lanes observes nothing")
    for lane, assigned in lanes.items():
        if not assigned:
            raise ObservationError(f"lane {lane!r} is assigned no files")
        outside = sorted(set(assigned) - fileset)
        if outside:
            raise ObservationError(f"lane {lane!r} assigns files outside the inventory: {outside[:3]}")
    for f, reason in skipped.items():
        if f not in fileset:
            raise ObservationError(f"skipped file {f!r} is not in the inventory")
        if not str(reason or "").strip():
            raise ObservationError(f"skipped file {f!r} has no reason")

    included = set()
    for assigned in lanes.values():
        included.update(assigned)
    unassigned = sorted(fileset - included - set(skipped))

    payload = {
        "lane": STALE_LANE,
        "scanned": files,
        "entries": entries,
        "catalog_hash": catalog_hash(entries),
        "plan": {"lanes": {k: sorted(v) for k, v in lanes.items()},
                 "skipped": dict(skipped)},
        "unassigned": unassigned,
    }
    _reject_clean(payload, "the catalog")
    run.put("catalog", "catalog", payload)
    return payload["catalog_hash"]


def record_report(run: RunState, lane: str, claimed_files: list[str],
                  bound_catalog_hash: str, findings: list[dict],
                  stale_assessments: dict, failed_files: dict | None = None) -> None:
    """Record one later lane's report, bound to the catalog.

    The lane's own claims are validated against the plan rather than trusted:
    claimed files must equal the assignment exactly, every occurrence must sit
    inside it, and every catalog entry must carry a substantive assessment.
    """
    cat = _catalog(run)
    if lane not in cat["plan"]["lanes"]:
        raise ObservationError(f"lane {lane!r} is not in the recorded plan")
    if bound_catalog_hash != cat["catalog_hash"]:
        raise ObservationError(
            f"lane {lane!r} is bound to a different catalog; refusing a report against superseded evidence")
    assigned = cat["plan"]["lanes"][lane]
    if sorted(claimed_files) != assigned:
        raise ObservationError(
            f"lane {lane!r} claims a file set that is not exactly its assignment")

    seen_ids = set()
    for f in findings:
        fid = f.get("finding_id")
        if not fid or fid in seen_ids:
            raise ObservationError(f"finding ids must be unique and non-empty (lane {lane!r})")
        seen_ids.add(fid)
        occ = f.get("occurrences") or []
        if not occ:
            raise ObservationError(f"finding {fid!r} has no occurrence evidence")
        for o in occ:
            if o.get("path") not in set(assigned):
                raise ObservationError(
                    f"finding {fid!r} cites {o.get('path')!r}, outside lane {lane!r}'s assignment")
            if not str(o.get("evidence") or "").strip():
                raise ObservationError(f"finding {fid!r} has an occurrence with no evidence")

    entry_ids = {e["id"] for e in cat["entries"]}
    if set(stale_assessments) != entry_ids:
        missing = sorted(entry_ids - set(stale_assessments))
        extra = sorted(set(stale_assessments) - entry_ids)
        raise ObservationError(
            f"lane {lane!r} must assess every catalog entry exactly: missing={missing[:3]} extra={extra[:3]}")
    for eid, a in stale_assessments.items():
        if a.get("verdict") not in ASSESS_VERDICTS:
            raise ObservationError(f"assessment of {eid!r} has verdict {a.get('verdict')!r}")
        if not str(a.get("reason") or "").strip():
            raise ObservationError(f"assessment of {eid!r} is not substantive (no reason)")

    failed_files = failed_files or {}
    for f, reason in failed_files.items():
        if f not in set(assigned):
            raise ObservationError(f"failed file {f!r} is outside lane {lane!r}'s assignment")
        if not str(reason or "").strip():
            raise ObservationError(f"failed file {f!r} has no reason")

    payload = {
        "lane": lane,
        "claimed_files": sorted(claimed_files),
        "catalog_hash": bound_catalog_hash,
        "findings": findings,
        "stale_assessments": stale_assessments,
        "failed_files": failed_files,
    }
    _reject_clean(payload, "a lane report")
    run.put(f"report:{lane}", "report", payload)


def _all_reports(run: RunState) -> dict[str, dict]:
    return {n["payload"]["lane"]: n["payload"] for n in run.nodes("report").values()}


def coverage(run: RunState) -> dict:
    """Per-file disclosure for the return surface: included / skipped / failed / unassigned."""
    cat = _catalog(run)
    reports = _all_reports(run)
    failed = {}
    for lane, rep in reports.items():
        for f, reason in rep["failed_files"].items():
            failed[f] = f"{lane}: {reason}"
    included = sorted(
        set().union(*(set(v) for v in cat["plan"]["lanes"].values())) - set(failed))
    return {
        "included": included,
        "skipped": cat["plan"]["skipped"],
        "failed": failed,
        "unassigned": cat["unassigned"],
        "lanes_planned": sorted(cat["plan"]["lanes"]),
        "lanes_reported": sorted(reports),
    }


def record_synthesis(run: RunState, classes: list[dict]) -> None:
    """Conserve every occurrence and every implicated entry into exactly one class.

    Refuses to exist while any lane is missing, any file is failed or
    unassigned, or the relational contract does not hold. Partial evidence
    stays on disk; finalization stays unreachable.
    """
    cat = _catalog(run)
    reports = _all_reports(run)

    missing_lanes = sorted(set(cat["plan"]["lanes"]) - set(reports))
    if missing_lanes:
        raise ObservationError(f"synthesis refused: lanes without reports: {missing_lanes}")
    if cat["unassigned"]:
        raise ObservationError(
            f"synthesis refused: unassigned files: {cat['unassigned'][:3]}")
    failed = [f for rep in reports.values() for f in rep["failed_files"]]
    if failed:
        raise ObservationError(f"synthesis refused: failed files: {sorted(failed)[:3]}")

    universe: set[tuple] = set()
    for lane, rep in reports.items():
        for f in rep["findings"]:
            for i in range(len(f["occurrences"])):
                universe.add((lane, f["finding_id"], i))

    claimed: list[tuple] = []
    seen_class_ids = set()
    seen_refs: list[str] = []
    for c in classes:
        cid = c.get("class_id")
        if not cid or cid in seen_class_ids:
            raise ObservationError("class ids must be unique and non-empty")
        seen_class_ids.add(cid)
        if c.get("disposition") not in DISPOSITIONS:
            raise ObservationError(f"class {cid!r} has disposition {c.get('disposition')!r}")
        if not str(c.get("mechanism") or "").strip():
            raise ObservationError(f"class {cid!r} names no mechanism")
        occ = c.get("occurrences") or []
        if not occ:
            raise ObservationError(f"class {cid!r} holds no occurrences")
        for o in occ:
            claimed.append((o.get("lane"), o.get("finding_id"), o.get("index")))
        seen_refs.extend(c.get("stale_refs") or [])

    claimed_set = set(claimed)
    if len(claimed) != len(claimed_set):
        dupes = sorted({t for t in claimed if claimed.count(t) > 1})
        raise ObservationError(f"occurrence claimed by more than one class: {dupes[:3]}")
    dropped = sorted(universe - claimed_set)
    if dropped:
        raise ObservationError(f"synthesis drops occurrences: {dropped[:3]}")
    invented = sorted(claimed_set - universe)
    if invented:
        raise ObservationError(f"synthesis invents occurrences no lane reported: {invented[:3]}")

    implicated = {
        eid
        for rep in reports.values()
        for eid, a in rep["stale_assessments"].items()
        if a["verdict"] == "implicated"
    }
    refs_set = set(seen_refs)
    if len(seen_refs) != len(refs_set):
        raise ObservationError("a stale entry is referenced by more than one class")
    unrouted = sorted(implicated - refs_set)
    if unrouted:
        raise ObservationError(
            f"implicated catalog entries not routed to any class: {unrouted[:3]}")
    overreach = sorted(refs_set - implicated)
    if overreach:
        raise ObservationError(
            f"classes reference entries no lane implicated: {overreach[:3]}")

    payload = {"classes": classes, "catalog_hash": cat["catalog_hash"]}
    _reject_clean(payload, "synthesis")
    run.put("synthesis", "synthesis", payload)
