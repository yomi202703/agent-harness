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
"""

import sys

from ledger import Ledger


EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}


def _is_int_generation(gen):
    # bool is a subclass of int; reject it the same as any non-int.
    return isinstance(gen, int) and not isinstance(gen, bool)


def _safe_latest(led, kind, findings, os_errors):
    """Return latest records for kind, or None if the read raised.

    ValueError becomes a finding (checked-but-damaged path). OSError is
    recorded separately so the audit can return unevaluated: a crash is not
    one of the three verdicts, and an unreadable file means nothing was
    checked for that kind.
    """
    try:
        return led.latest(kind)
    except ValueError as exc:
        findings.append(str(exc))
        return None
    except OSError as exc:
        os_errors.append(f"cannot read {led.path(kind)}: {exc}")
        return None


def _check_generation(rec, findings):
    """Validate generation on a record. Report and return False if bad."""
    gen = rec.get("generation")
    if not _is_int_generation(gen):
        findings.append(
            f"record {rec.get('id')!r} has non-int generation: {gen!r}"
        )
        return False
    return True


def audit(led):
    findings = []
    os_errors = []
    sightings = _safe_latest(led, "sighting", findings, os_errors)
    mechanisms = _safe_latest(led, "mechanism", findings, os_errors)
    contradictions = _safe_latest(led, "contradiction", findings, os_errors)
    windows = _safe_latest(led, "window", findings, os_errors)

    # Unreadable ledger files: nothing was checked.
    if os_errors:
        return "unevaluated", os_errors

    reads = (sightings, mechanisms, contradictions, windows)
    if all(r is None for r in reads):
        # Every kind failed to load; nothing was checked.
        return "unevaluated", findings

    # Failed reads stay out of further checks; treat them as empty for scoring.
    sightings = sightings if sightings is not None else []
    mechanisms = mechanisms if mechanisms is not None else []
    contradictions = contradictions if contradictions is not None else []
    windows = windows if windows is not None else []

    # Contradictions count as content: a ledger holding only contradictions
    # must still be checked, not reported empty.
    if (not sightings and not mechanisms and not windows
            and not contradictions):
        if findings:
            # At least one kind loaded empty, another kind is damaged: checked.
            return "fail", findings
        return "unevaluated", ["ledger is empty: nothing to check"]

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

    sighting_ids = {rec["id"] for rec in sightings}
    referenced = set()
    for mech in mechanisms:
        for ref in mech.get("sightings", []):
            referenced.add(ref)
            if ref not in sighting_ids:
                findings.append(
                    f"dangling reference: mechanism {mech['id']} cites {ref}")
        if mech.get("status") == "admitted":
            if not mech.get("prevents"):
                findings.append(
                    f"admitted mechanism {mech['id']} has empty prevents")
            if not mech.get("applies_to"):
                findings.append(
                    f"admitted mechanism {mech['id']} has empty applies_to")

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
        key = (gen, rec["window"])
        window_keys.add(key)
        if rec.get("state") == "complete":
            complete_keys.add(key)

    for sight in sightings:
        gen = sight.get("generation")
        if not _is_int_generation(gen):
            continue
        key = (gen, sight["window"])
        if key not in window_keys:
            findings.append(
                f"sighting {sight['id']} has no window record for "
                f"window {sight['window']!r} generation {gen}"
            )
        elif key in complete_keys and sight["id"] not in referenced:
            findings.append(
                f"orphan sighting {sight['id']} in closed window {key[1]}: "
                "no mechanism references it and it is not a reject")

    for con in contradictions:
        if con.get("resolution") not in (None, "undecided") \
                and con.get("cause") in (None, "undecided"):
            findings.append(
                f"contradiction {con['id']} is resolved but its cause is "
                "undecided")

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
