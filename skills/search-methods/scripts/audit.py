"""Ledger self-consistency audit.

Exits three-valued. An empty ledger is `unevaluated`, never `pass`: reporting
that nothing was found wrong when nothing was checked is the failure this whole
runner is built to avoid. A ledger that cannot be read at all is also
`unevaluated` rather than `fail`, because failing implies a check found
something wrong.

Ledger.latest raises ValueError on a non-int rev; window helpers raise on a
non-int generation or a non-YYYY-MM window. This audit must not die on those:
each ledger read is caught and turned into a finding that names the exception
message. A crashed audit is not a verdict. OSError (permission denied, or a
directory where a jsonl file should be) is unevaluated: nothing was checked.

A structurally damaged record (missing fields, wrong types) must not read as a
sound ledger. Schema checks run before consistency checks; failures become
findings and never raise.
"""

import sys

from ledger import Ledger

EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}

# Kinds the audit loads. Order is fixed so findings stay stable.
AUDIT_KINDS = ("sighting", "reject", "mechanism", "contradiction", "window")


def _is_int_generation(gen):
    # bool is a subclass of int; reject it the same as any non-int.
    return isinstance(gen, int) and not isinstance(gen, bool)


def _precheck_paths(led, os_errors):
    """Mark ledger paths that exist but are not readable regular files.

    A broken symlink, a directory, or any non-file at a ledger path is not an
    empty ledger. Absent paths are fine (treated as empty later).
    """
    for kind in AUDIT_KINDS:
        path = led.path(kind)
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            os_errors.append(f"cannot read {path}: {exc}")
            continue
        # Directory entry is present (including a broken symlink).
        if not path.is_file():
            os_errors.append(f"cannot read {path}: not a regular file")


def _safe_latest(led, kind, findings, os_errors):
    """Return latest records for kind, or None if the read raised.

    ValueError, KeyError, TypeError, and AttributeError become findings
    (checked-but-damaged path). A bare Exception is never caught. OSError is
    recorded separately so the audit can return unevaluated: a crash is not
    one of the three verdicts, and an unreadable file means nothing was
    checked for that kind.
    """
    try:
        return led.latest(kind)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        findings.append(f"{type(exc).__name__}: {exc}")
        return None
    except OSError as exc:
        os_errors.append(f"cannot read {led.path(kind)}: {exc}")
        return None


def _record_id(rec):
    return rec.get("id")


def _missing_field(rec, field, findings):
    if field not in rec:
        findings.append(
            f"record {_record_id(rec)!r} missing required field {field}"
        )
        return True
    return False


def _check_id_is_string(rec, findings):
    """Every record's id must be a string. Violation names the record and field."""
    rid = _record_id(rec)
    if "id" not in rec:
        findings.append(
            f"record {rid!r} missing required field id"
        )
        return
    if not isinstance(rid, str):
        findings.append(
            f"record {rid!r} field id: expected string, "
            f"got {type(rid).__name__}"
        )


def _check_sighting_schema(rec, findings):
    for field in ("generation", "window", "surface", "id"):
        _missing_field(rec, field, findings)


def _check_mechanism_schema(rec, findings):
    rid = _record_id(rec)
    if "sightings" not in rec:
        findings.append(
            f"record {rid!r} missing required field sightings"
        )
    else:
        sightings = rec["sightings"]
        if not isinstance(sightings, list):
            findings.append(
                f"record {rid!r} field sightings: expected list of strings, "
                f"got {type(sightings).__name__}"
            )
        elif any(not isinstance(item, str) for item in sightings):
            findings.append(
                f"record {rid!r} field sightings: expected list of strings, "
                "contains non-string"
            )
    if "status" not in rec:
        findings.append(
            f"record {rid!r} missing required field status"
        )
    elif not isinstance(rec["status"], str):
        findings.append(
            f"record {rid!r} field status: expected string, "
            f"got {type(rec['status']).__name__}"
        )


def _check_contradiction_schema(rec, findings):
    rid = _record_id(rec)
    if "between" not in rec:
        findings.append(
            f"record {rid!r} missing required field between"
        )
    elif not isinstance(rec["between"], list):
        findings.append(
            f"record {rid!r} field between: expected list, "
            f"got {type(rec['between']).__name__}"
        )
    for field in ("cause", "resolution"):
        if field not in rec:
            # Absent is treated as null for these optional-shape fields.
            continue
        value = rec[field]
        if value is not None and not isinstance(value, str):
            findings.append(
                f"record {rid!r} field {field}: expected string or null, "
                f"got {type(value).__name__}"
            )


def _is_int_or_null(value):
    # bool is a subclass of int; reject it the same as any non-int.
    if value is None:
        return True
    return isinstance(value, int) and not isinstance(value, bool)


def _check_window_schema(rec, findings):
    for field in (
        "generation", "window", "state",
        "new_mechanisms", "new_contradictions",
    ):
        _missing_field(rec, field, findings)
    rid = _record_id(rec)
    for field in ("new_mechanisms", "new_contradictions"):
        if field not in rec:
            continue
        value = rec[field]
        if not _is_int_or_null(value):
            findings.append(
                f"record {rid!r} field {field}: expected int or null, "
                f"got {type(value).__name__}"
            )


def _schema_check(sightings, mechanisms, contradictions, windows, findings):
    """Validate fields consistency checks depend on. Never raise."""
    for rec in sightings:
        _check_id_is_string(rec, findings)
        _check_sighting_schema(rec, findings)
    for rec in mechanisms:
        _check_id_is_string(rec, findings)
        _check_mechanism_schema(rec, findings)
    for rec in contradictions:
        _check_id_is_string(rec, findings)
        _check_contradiction_schema(rec, findings)
    for rec in windows:
        _check_id_is_string(rec, findings)
        _check_window_schema(rec, findings)


def _check_generation(rec, findings):
    """Validate generation on a record. Report and return False if bad."""
    gen = rec.get("generation")
    if not _is_int_generation(gen):
        findings.append(
            f"record {rec.get('id')!r} has non-int generation: {gen!r}"
        )
        return False
    return True


def _reject_check(rejects, findings):
    """Read the reject ledger, which until now nothing did.

    Two things are worth failing on. A reject with no reason is a row that
    records something was dropped without recording why, which is the same
    silence the reject ledger exists to prevent. And a reason beginning
    `unhandled:` is `Ledger._unhandled_reject` reporting an exception that
    reached the worker-data boundary: a defect in this code rather than in the
    data, written down faithfully and then read by nobody. A generation must not
    close over either.
    """
    for rec in rejects:
        reason = rec.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            findings.append(
                f"reject {_record_id(rec)!r} has no reason: {reason!r}"
            )
            continue
        if reason.startswith("unhandled:"):
            findings.append(
                f"reject {_record_id(rec)!r} records an unhandled failure at "
                f"the worker-data boundary: {reason}"
            )


def audit(led):
    findings = []
    os_errors = []

    # Paths that exist but are not openable regular files are not empty.
    _precheck_paths(led, os_errors)
    if os_errors:
        return "unevaluated", os_errors

    sightings = _safe_latest(led, "sighting", findings, os_errors)
    mechanisms = _safe_latest(led, "mechanism", findings, os_errors)
    contradictions = _safe_latest(led, "contradiction", findings, os_errors)
    windows = _safe_latest(led, "window", findings, os_errors)
    rejects = _safe_latest(led, "reject", findings, os_errors)

    # Unreadable ledger files: nothing was checked.
    if os_errors:
        return "unevaluated", os_errors

    reads = (sightings, mechanisms, contradictions, windows, rejects)
    if all(r is None for r in reads):
        # Every kind failed to load; nothing was checked.
        return "unevaluated", findings

    # Failed reads stay out of further checks; treat them as empty for scoring.
    sightings = sightings if sightings is not None else []
    mechanisms = mechanisms if mechanisms is not None else []
    contradictions = contradictions if contradictions is not None else []
    windows = windows if windows is not None else []
    rejects = rejects if rejects is not None else []

    _reject_check(rejects, findings)

    # Contradictions count as content: a ledger holding only contradictions
    # must still be checked, not reported empty. Rejects do not count: a ledger
    # of nothing but rejects has no material in it, and calling that checked
    # would let a run that accepted nothing at all report a pass.
    if (not sightings and not mechanisms and not windows
            and not contradictions):
        if findings:
            # At least one kind loaded empty, another kind is damaged: checked.
            return "fail", findings
        return "unevaluated", ["ledger is empty: nothing to check"]

    # Schema first: a damaged structure must not look like a sound ledger.
    _schema_check(sightings, mechanisms, contradictions, windows, findings)

    # Validate generation on every record that carries one. Do not raise:
    # a damaged ledger must survive and report.
    for rec in sightings:
        _check_generation(rec, findings)
    for rec in windows:
        _check_generation(rec, findings)
    for rec in contradictions:
        _check_generation(rec, findings)
    for rec in mechanisms:
        if "generation" in rec:
            _check_generation(rec, findings)

    sighting_ids = {
        rec["id"] for rec in sightings if isinstance(rec.get("id"), str)
    }
    referenced = set()
    for mech in mechanisms:
        refs = mech.get("sightings")
        # Schema already reported bad shapes; skip them here so we never raise.
        if not isinstance(refs, list):
            continue
        for ref in refs:
            if not isinstance(ref, str):
                continue
            referenced.add(ref)
            if ref not in sighting_ids:
                findings.append(
                    f"dangling reference: mechanism {mech.get('id')} cites {ref}")
        if mech.get("status") == "admitted":
            if not mech.get("prevents"):
                findings.append(
                    f"admitted mechanism {mech.get('id')} has empty prevents")
            if not mech.get("applies_to"):
                findings.append(
                    f"admitted mechanism {mech.get('id')} has empty applies_to")

    # All known (generation, window) keys from window records with a valid gen.
    window_keys = set()
    # Only complete windows make an unreferenced sighting a finding.
    # partial/failed windows died before merge, so their sightings are
    # supposed to be unattached; that is normal, not an orphan.
    complete_keys = set()
    for rec in windows:
        gen = rec.get("generation")
        if not _is_int_generation(gen):
            continue
        win = rec.get("window")
        if not isinstance(win, str):
            continue
        key = (gen, win)
        window_keys.add(key)
        if rec.get("state") == "complete":
            complete_keys.add(key)

    for sight in sightings:
        gen = sight.get("generation")
        if not _is_int_generation(gen):
            continue
        win = sight.get("window")
        sid = sight.get("id")
        if not isinstance(win, str) or not isinstance(sid, str):
            continue
        key = (gen, win)
        if key not in window_keys:
            findings.append(
                f"sighting {sid} has no window record for "
                f"window {win!r} generation {gen}"
            )
        elif key in complete_keys and sid not in referenced:
            findings.append(
                f"orphan sighting {sid} in closed window {key[1]}: "
                "no mechanism references it and it is not a reject")

    for con in contradictions:
        if con.get("resolution") not in (None, "undecided") \
                and con.get("cause") in (None, "undecided"):
            findings.append(
                f"contradiction {con.get('id')} is resolved but its cause is "
                "undecided")

    # A complete window whose surface looks empty (hits not a positive int) and
    # has no sightings for that generation/window/surface must carry
    # empty_corroborated. Without it the empty could be a laundered single
    # uncorroborated observation (run_window re-walk hole). Malformed surface
    # entries are skipped, not raised.
    for rec in windows:
        if rec.get("state") != "complete":
            continue
        gen = rec.get("generation")
        if not _is_int_generation(gen):
            continue
        win = rec.get("window")
        if not isinstance(win, str):
            continue
        surfaces = rec.get("surfaces")
        if not isinstance(surfaces, dict):
            continue
        for surface_name, entry in surfaces.items():
            if not isinstance(entry, dict):
                continue
            hits = entry.get("hits")
            # bool is a subclass of int; True must not count as hits=1.
            if (isinstance(hits, int) and not isinstance(hits, bool)
                    and hits > 0):
                continue
            if entry.get("empty_corroborated") is True:
                continue
            has_sighting = False
            for sight in sightings:
                if (sight.get("generation") == gen
                        and sight.get("window") == win
                        and sight.get("surface") == surface_name):
                    has_sighting = True
                    break
            if has_sighting:
                continue
            # Reject-only surfaces are legitimately complete under
            # acquire_surface (rows mean not an empty observation) yet leave no
            # sightings. Do not flag them. Malformed attempts must not raise
            # and must not suppress the finding.
            attempts = entry.get("attempts")
            if isinstance(attempts, list):
                has_reject = False
                for att in attempts:
                    if not isinstance(att, dict):
                        continue
                    rejected = att.get("rejected")
                    if (isinstance(rejected, int)
                            and not isinstance(rejected, bool)
                            and rejected > 0):
                        has_reject = True
                        break
                if has_reject:
                    continue
            findings.append(
                f"complete window {rec.get('id')} surface {surface_name!r}: "
                "empty observation without empty_corroborated"
            )

    return ("fail" if findings else "pass"), findings


def main(argv):
    root = argv[1] if len(argv) > 1 else "ledger"
    verdict, findings = audit(Ledger(root))
    for finding in findings:
        print(finding)
    print(f"AUDIT: {verdict} ({len(findings)} findings)")
    return EXIT[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
