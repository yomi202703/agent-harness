"""Ledger self-consistency audit.

Exits three-valued. An empty ledger is `unevaluated`, never `pass`: reporting
that nothing was found wrong when nothing was checked is the failure this whole
runner is built to avoid. A ledger that cannot be read at all is also
`unevaluated` rather than `fail`, because failing implies a check found
something wrong.

Ledger.latest raises ValueError on a non-int rev; window helpers raise on a
non-int generation or a non-YYYY-MM window. This audit must not die on those:
each ledger read is caught and turned into a finding that names the exception
message. A crashed audit is not a verdict.
"""

import sys

from ledger import Ledger
from window import CLOSED_STATES

EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}


def _safe_latest(led, kind, findings):
    """Return latest records for kind, or None if the read raised ValueError.

    Appends a finding that names the exception message. The audit never writes,
    so it never passes require_existing to append.
    """
    try:
        return led.latest(kind)
    except ValueError as exc:
        findings.append(str(exc))
        return None


def audit(led):
    findings = []
    sightings = _safe_latest(led, "sighting", findings)
    mechanisms = _safe_latest(led, "mechanism", findings)
    contradictions = _safe_latest(led, "contradiction", findings)
    windows = _safe_latest(led, "window", findings)

    reads = (sightings, mechanisms, contradictions, windows)
    if all(r is None for r in reads):
        # Every kind failed to load; nothing was checked.
        return "unevaluated", findings

    # Failed reads stay out of further checks; treat them as empty for scoring.
    sightings = sightings if sightings is not None else []
    mechanisms = mechanisms if mechanisms is not None else []
    contradictions = contradictions if contradictions is not None else []
    windows = windows if windows is not None else []

    if not sightings and not mechanisms and not windows:
        if findings:
            # At least one kind loaded empty, another kind is damaged: checked.
            return "fail", findings
        return "unevaluated", ["ledger is empty: nothing to check"]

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

    closed_windows = {
        (rec["generation"], rec["window"])
        for rec in windows if rec["state"] in CLOSED_STATES
    }
    for sight in sightings:
        key = (sight["generation"], sight["window"])
        if key in closed_windows and sight["id"] not in referenced:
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
