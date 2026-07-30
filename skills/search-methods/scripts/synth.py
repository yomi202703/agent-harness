"""Generate the one-page synthesis, and refuse a document the ledger cannot back.

The generator only assembles ledger fields, so it cannot introduce an unbacked
claim by construction. `validate` is the half that matters: it is what catches a
document somebody edited by hand, and it is tested from the refusing side.

Ledger.latest raises ValueError on a damaged record; Ledger.read raises
ValueError on a line that is not a JSON object. A read failure must surface as
a refusal to generate (or unevaluated on validate), never as a traceback.
"""

import re
import sys

from fold import FOLDED_STATUS
from ledger import Ledger

MECH_ID = re.compile(r"\bm-\d{6}\b")
CON_ID = re.compile(r"\bk-\d{6}\b")
QUOTE = re.compile(r"^> (.+)$", re.MULTILINE)

EXIT = {"pass": 0, "fail": 1, "unevaluated": 2}


def _load_views(led):
    """Read the three kinds generate and validate need.

    Any ValueError from the ledger (malformed line, non-object, non-int rev)
    is re-raised with a refuse prefix so the caller never sees a raw traceback
    as the product of a generation attempt.
    """
    try:
        sightings = list(led.latest("sighting"))
        mechanisms = list(led.latest("mechanism"))
        contradictions = list(led.latest("contradiction"))
    except ValueError as exc:
        raise ValueError(f"refuse to generate: {exc}") from exc
    return sightings, mechanisms, contradictions


def generate(led):
    sightings_list, mechanisms, contradictions = _load_views(led)
    sightings = {rec["id"]: rec for rec in sightings_list}
    lines = ["# Search methodology (generated from the ledger)", ""]
    lines.append("Every section is a mechanism id. Every quoted line is a verbatim")
    lines.append("span from a source. Nothing here is written by hand.")
    lines.append("")

    for mech in mechanisms:
        # A mechanism folded into another leaves the synthesis but stays in the
        # ledger, so `validate` below can still resolve a citation to it.
        if mech.get("status") == FOLDED_STATUS:
            continue
        lines.append(f"## {mech['id']} {mech['what']}")
        lines.append("")
        lines.append(f"Prevents: {mech.get('prevents', '')}")
        lines.append(f"Applies to: {mech.get('applies_to', {})}")
        lines.append(f"Status: {mech.get('status', '')}")
        lines.append("")
        for ref in mech.get("sightings", []):
            sight = sightings.get(ref)
            if not sight:
                continue
            lines.append(f"> {sight['span']}")
            lines.append(f"  {ref} {sight['source_url']} {sight['source_date']} "
                         f"span_check={sight.get('span_check')}")
        lines.append("")

    lines.append("## undecided")
    lines.append("")
    lines.append("Contradictions that are still open, and whether anyone has looked.")
    lines.append("")
    for con in contradictions:
        if con.get("resolution") not in (None, "undecided"):
            continue
        looked = "dug" if con.get("dug_at") is not None else "never dug"
        lines.append(f"- {con['id']} {con.get('what_conflicts', '')} "
                     f"[cause={con.get('cause')}, {looked}]")
    lines.append("")
    return "\n".join(lines)


MECH_SECTION = re.compile(r"^##\s+(m-\d{6})\b")
ANY_SECTION = re.compile(r"^##\s+")


def validate(led, text):
    """Three-valued: pass, fail, or unevaluated.

    An empty ledger is unevaluated, never pass: nothing was checked. A damaged
    ledger (ValueError on read) is also unevaluated: a crash is not a verdict.
    A quote is valid only when its span belongs to a sighting the surrounding
    mechanism section references. A document that cites no mechanism while the
    ledger holds at least one is a fail, not a free-text pass.
    """
    try:
        mechanisms_list = list(led.latest("mechanism"))
        contradictions_list = list(led.latest("contradiction"))
        sightings_list = list(led.latest("sighting"))
    except ValueError as exc:
        return "unevaluated", [f"refuse to generate: {exc}"]

    mechanisms = {rec["id"]: rec for rec in mechanisms_list}
    contradictions = {rec["id"] for rec in contradictions_list}
    spans = set()
    span_to_sights = {}
    for rec in sightings_list:
        spans.add(rec["span"])
        span_to_sights.setdefault(rec["span"], set()).add(rec["id"])

    if not mechanisms and not contradictions and not spans:
        return "unevaluated", ["ledger is empty: nothing to validate against"]

    findings = []
    cited_mechs = set(MECH_ID.findall(text))
    if mechanisms and not cited_mechs:
        findings.append(
            "document cites no mechanism while the ledger holds at least one")
    for mech_id in cited_mechs:
        if mech_id not in mechanisms:
            findings.append(f"document cites {mech_id}, which is not in the ledger")
    for con_id in set(CON_ID.findall(text)):
        if con_id not in contradictions:
            findings.append(f"document cites {con_id}, which is not in the ledger")

    current_mech = None
    for line in text.splitlines():
        head = MECH_SECTION.match(line)
        if head:
            current_mech = head.group(1)
            continue
        if ANY_SECTION.match(line):
            current_mech = None
            continue
        qm = QUOTE.match(line)
        if not qm:
            continue
        quoted = qm.group(1).strip()
        if quoted not in spans:
            findings.append(f"quoted span is not a ledger span: {quoted[:80]!r}")
            continue
        if current_mech is None:
            findings.append(
                f"quoted span appears outside a mechanism section: {quoted[:80]!r}")
            continue
        if current_mech not in mechanisms:
            findings.append(
                f"quoted span sits under unknown mechanism {current_mech}: "
                f"{quoted[:80]!r}")
            continue
        allowed = set(mechanisms[current_mech].get("sightings") or [])
        if not (span_to_sights.get(quoted, set()) & allowed):
            findings.append(
                f"quoted span is not referenced by {current_mech}: {quoted[:80]!r}")

    return ("fail" if findings else "pass"), findings


def main(argv):
    root = argv[2] if len(argv) > 2 else "ledger"
    led = Ledger(root)
    if len(argv) > 1 and argv[1] == "--check":
        verdict, findings = validate(led, sys.stdin.read())
        for finding in findings:
            print(finding)
        print(f"SYNTH: {verdict} ({len(findings)} findings)")
        return EXIT[verdict]
    try:
        sys.stdout.write(generate(led))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT["fail"]
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
