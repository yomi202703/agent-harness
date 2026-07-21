"""Class closure and the separation of local results from global clean.

Phase 3 of `_dev/plan/rika-chan-parallel-blind-sweep.md`, a standalone
primitive on top of the phase-1 RunState and the phase-2 observation DAG.
Within one run the target is frozen: observation is read-only, so a class may
close as `fixed` only when its full-inventory zero-check passes against the
same manifest every other node was recorded under. Re-verification after a
mutation is a new run's job, and the recheck helper here is what forces that
run to re-cover the ground a prior run dismissed.

The separation this file exists to hold:

- A zero-check that finds occurrences is a finding, raised to the caller and
  never persisted. Only a passing check becomes evidence.
- A closure resolves every promoted class exactly once: `fixed` demands that
  class's persisted passing zero-check; `present` and `preserve` stay open
  with a reason and are declared in the closure's `open` list, which is what
  finalization reads to refuse a global verdict.
- No payload below finalization may carry the word "clean". Local statuses
  are spelled as themselves: closed_fixed, open_present, open_preserve,
  dismissed.
"""

from __future__ import annotations

from evidence_state import EvidenceError, RunState
from observation_dag import ObservationError, coverage, inventory_files, reject_clean

RESOLUTIONS = ("fixed", "present", "preserve")


class ZeroCheckFailed(EvidenceError):
    """The class-wide check found occurrences: a finding to adjudicate, not state."""


def _synthesis(run: RunState) -> dict:
    nodes = run.nodes("synthesis")
    if "synthesis" not in nodes:
        raise ObservationError("no synthesis recorded; closure has nothing to resolve")
    return nodes["synthesis"]["payload"]


def _promoted(run: RunState) -> dict[str, dict]:
    return {c["class_id"]: c for c in _synthesis(run)["classes"]
            if c["disposition"] == "promoted"}


def record_zero_check(run: RunState, class_id: str, query: str,
                      scanned_files: list[str], remaining_occurrences: list[dict]) -> None:
    """Persist a class-wide zero-check, only if it passed.

    The check must name its mechanism/query (so it is rerunnable), must have
    scanned the full inventory (a subset scan proves nothing class-wide), and
    must have found nothing. Anything found is raised as ZeroCheckFailed and
    no node is written.
    """
    promoted = _promoted(run)
    if class_id not in promoted:
        raise ObservationError(
            f"zero-check names {class_id!r}, which is not a promoted class")
    if not str(query or "").strip():
        raise ObservationError("a zero-check without a rerunnable query proves nothing")
    if sorted(scanned_files) != inventory_files(run):
        raise ObservationError(
            f"zero-check for {class_id!r} did not scan the full inventory")
    if remaining_occurrences:
        raise ZeroCheckFailed(
            f"class {class_id!r} still has {len(remaining_occurrences)} occurrence(s); "
            "a failed zero-check is a finding, not trusted state")
    payload = {"class_id": class_id, "query": query,
               "scanned": sorted(scanned_files), "passed": not remaining_occurrences}
    reject_clean(payload, "a zero-check")
    run.put(f"zero_check:{class_id}", "zero_check", payload)


def record_vacuous_zero_check(run: RunState) -> None:
    """Attest that there is nothing to zero-check: no promoted classes exist.

    A quiet run still has to prove its quiet. Without this, a run with no
    promoted classes could never carry a zero_check node and the DAG order
    would keep finalization unreachable forever. The attestation is a real
    check: it re-reads the synthesis and refuses if anything is promoted.
    """
    promoted = _promoted(run)
    if promoted:
        raise ObservationError(
            f"vacuous zero-check refused: promoted classes exist: {sorted(promoted)[:3]}")
    payload = {"class_id": None, "query": "promoted-classes == 0",
               "scanned": inventory_files(run), "passed": True}
    reject_clean(payload, "a zero-check")
    run.put("zero_check:vacuous", "zero_check", payload)


def record_closure(run: RunState, resolutions: dict) -> None:
    """Resolve every promoted class exactly once and declare what stays open.

    `resolutions`: {class_id: {"resolution": "fixed"|"present"|"preserve",
    "reason": str}}. `fixed` requires that class's persisted passing
    zero-check. `present`/`preserve` require a reason and are recorded in the
    closure's `open` list; finalization refuses a global verdict while that
    list is non-empty.
    """
    promoted = _promoted(run)
    if set(resolutions) != set(promoted):
        missing = sorted(set(promoted) - set(resolutions))
        extra = sorted(set(resolutions) - set(promoted))
        raise ObservationError(
            f"closure must resolve promoted classes exactly: missing={missing[:3]} extra={extra[:3]}")

    checks = {n["payload"]["class_id"] for n in run.nodes("zero_check").values()}
    open_classes = []
    for cid, r in resolutions.items():
        kind = r.get("resolution")
        if kind not in RESOLUTIONS:
            raise ObservationError(f"class {cid!r} has resolution {kind!r}")
        if kind == "fixed":
            if cid not in checks:
                raise ObservationError(
                    f"class {cid!r} resolved as fixed without a passing zero-check")
        else:
            if not str(r.get("reason") or "").strip():
                raise ObservationError(
                    f"class {cid!r} stays open as {kind!r} but names no reason")
            open_classes.append(cid)

    payload = {"resolutions": resolutions, "open": sorted(open_classes)}
    reject_clean(payload, "a closure")
    run.put("closure", "closure", payload)


def class_status(run: RunState) -> dict:
    """Local statuses only. The global verdict is finalization's alone."""
    synth = _synthesis(run)
    checks = {n["payload"]["class_id"] for n in run.nodes("zero_check").values()}
    closure_nodes = run.nodes("closure")
    resolutions = (closure_nodes["closure"]["payload"]["resolutions"]
                   if "closure" in closure_nodes else {})
    out = {}
    for c in synth["classes"]:
        cid = c["class_id"]
        if c["disposition"] == "dismissed":
            out[cid] = "dismissed"
        elif cid in resolutions:
            kind = resolutions[cid]["resolution"]
            out[cid] = "closed_fixed" if kind == "fixed" else f"open_{kind}"
        else:
            out[cid] = "zero_check_passed" if cid in checks else "unresolved"
    return out


def assert_prior_dismissals_covered(run: RunState, prior_dismissed_paths: list[str]) -> dict:
    """A new run over a changed target must re-cover the ground a prior run dismissed.

    For every file that carried a dismissed finding in the prior run: if it
    still exists it must be included in this run's observation (not skipped,
    not failed, not unassigned); if it is gone, its absence is reported rather
    than silently inherited. Dismissals never survive a target change on
    their own authority.
    """
    files = set(inventory_files(run))
    cov = coverage(run)
    included = set(cov["included"])
    reobserved, absent, uncovered = [], [], []
    for p in sorted(set(prior_dismissed_paths)):
        if p not in files:
            absent.append(p)
        elif p in included:
            reobserved.append(p)
        else:
            uncovered.append(p)
    if uncovered:
        raise ObservationError(
            f"prior dismissals not re-observed by this run: {uncovered[:3]}")
    return {"reobserved": reobserved, "absent": absent}
