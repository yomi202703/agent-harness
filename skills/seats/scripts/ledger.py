#!/usr/bin/env python3
"""Turn verdicts into the numbers that answer whether splitting into seats pays.

Nothing here calls an LLM and nothing here reads the tree. Every value is
arithmetic over the verdicts verify.py already produced, which is the point:
the screen this module renders is a template filled from records, so nobody has
to trust a summariser's reading of its own panel.

The measurement that is easy to fake and therefore stated plainly: subject
granularity varies by assertion type. text_at collapses to a path, so two
seats reading one large file for entirely different reasons always share a
subject; symbol keys on scope plus symbol, so near-identical seats rarely do.
unique_subject_rate therefore moves with a seat's TYPE MIX as well as its
coverage, and that is why `types` sits in the same row. One number read alone
is a number read wrong.
"""

import itertools
from statistics import NormalDist

import verify

# A seat can only assert about the tree if its catalogue tools reach the tree.
# external carries `tools: web` and nothing else, so it can produce none of
# the five types -- by design, doing exactly the job its entry describes.
# Scoring it decidable_rate 0 would print "this seat is writing commentary"
# about correct work, which is the metric punishing the catalogue.
TREE_REACHING_TOOLS = frozenset({"read", "grep", "shell"})

TYPE_BUCKETS = ("text_at", "symbol", "count_relation", "command_result")


def assertion_capable(seat):
    """True if the seat's catalogue tools can reach the verification root."""
    return bool(set(seat.tools) & TREE_REACHING_TOOLS)


def subject_of(assertion):
    """Return the subject key for an assertion, or None.

    The subject is what two seats can be said to have looked at the same
    thing about. symbol_present and symbol_absent share one key on purpose:
    they are opposite claims about the same trial, and giving them separate
    keys would let a seat avoid ever sharing a subject by picking the mirror.
    """
    if not isinstance(assertion, dict):
        return None
    kind = assertion.get("type")
    if kind == "text_at":
        path = assertion.get("path")
        return f"text_at:{path}" if path else None
    if kind in ("symbol_present", "symbol_absent", "count_relation"):
        scope = assertion.get("scope")
        token = assertion.get("symbol") or assertion.get("pattern")
        if not scope or not token:
            return None
        return f"symbol:{scope}:{token}"
    if kind == "command_result":
        argv = assertion.get("argv")
        if not isinstance(argv, list) or not argv:
            return None
        return "command:" + " ".join(str(part) for part in argv[:2])
    return None


def _bucket(assertion):
    kind = (assertion or {}).get("type")
    if kind in ("symbol_present", "symbol_absent"):
        return "symbol"
    return kind if kind in TYPE_BUCKETS else None


def _rate(numerator, denominator):
    """None when the denominator is zero: no data is not a score of zero."""
    if denominator == 0:
        return None
    return numerator / denominator


def _findings_of(row):
    payload = row.get("payload") or {}
    findings = payload.get("findings")
    return findings if isinstance(findings, list) else []


def seat_metrics(seat_rows, verdicts, seats):
    """Return {seat_id: metrics} for every seat that landed.

    seats maps a seat id to its catalogue entry. A hole contributes no row at
    all: a seat that never ran is not a seat that asserted nothing, and the
    whole skill exists to keep those two apart.
    """
    subjects_by_seat = {}
    raw = {}

    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        counts = {"held": 0, "refuted": 0, "interpretive": 0, "malformed": 0,
                  "unverifiable": 0}
        types = {name: 0 for name in TYPE_BUCKETS}
        subjects = set()
        findings = _findings_of(row)

        for index, finding in enumerate(findings):
            assertion = (finding or {}).get("assertion")
            bucket = _bucket(assertion)
            if bucket:
                types[bucket] += 1
            subject = subject_of(assertion)
            if subject:
                subjects.add(subject)
            verdict = verdicts.get((seat_id, index))
            if verdict is None:
                continue
            name = verdict.verdict.split(":", 1)[0]
            if name in counts:
                counts[name] += 1

        subjects_by_seat[seat_id] = subjects
        raw[seat_id] = {"counts": counts, "types": types,
                        "subjects": subjects, "findings": len(findings)}

    out = {}
    for seat_id, data in raw.items():
        counts = data["counts"]
        total = data["findings"]
        decidable = counts["held"] + counts["refuted"]
        others = set()
        for other_id, other in subjects_by_seat.items():
            if other_id != seat_id:
                others |= other
        unique = data["subjects"] - others

        # Catalogue is keyed by base id; rows carry instance ids (Task 8).
        seat = seats.get(verify.base_seat_id(seat_id))
        capable = assertion_capable(seat) if seat is not None else True

        metrics = {
            "findings": total,
            "held": counts["held"],
            "refuted": counts["refuted"],
            "interpretive": counts["interpretive"],
            "malformed": counts["malformed"],
            "unverifiable": counts["unverifiable"],
            "subjects": data["subjects"],
            "types": data["types"],
            "assertion_capable": capable,
            "refuted_rate": _rate(counts["refuted"], decidable),
            "decidable_rate": _rate(decidable, total),
            "malformed_rate": _rate(counts["malformed"], total),
            "unique_subject_rate": _rate(len(unique), len(data["subjects"])),
        }
        if not capable:
            for key in ("refuted_rate", "decidable_rate", "malformed_rate",
                        "unique_subject_rate"):
                metrics[key] = None
        out[seat_id] = metrics
    return out


def jaccard(left, right):
    """Overlap of two subject sets, or None when both are empty.

    None rather than 1.0 for two empty sets: two seats that asserted nothing
    are not identical, they are unmeasured, and 1.0 would go in the ledger as
    a finding about the panel.

    Stated limit, which belongs beside the number: this is agreement about
    WHERE the seats looked, not about WHAT they concluded. A high Jaccard with
    opposite verdicts is a panel working exactly as intended.
    """
    if not left and not right:
        return None
    union = left | right
    if not union:
        return None
    return len(left & right) / len(union)


def _refuted_subjects(seat_rows, verdicts):
    """{seat_id: {subject}} where at least one finding on it was refuted.

    "At least one" and not "all": held does not rescue. A seat that says one
    false and one true thing about the same file did say the false thing, and
    a rule that cancelled it would let any seat lower its own co-failure by
    adding a safe claim about the same subject.
    """
    out = {}
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        failed = set()
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "refuted":
                continue
            subject = subject_of((finding or {}).get("assertion"))
            if subject:
                failed.add(subject)
        out[seat_id] = failed
    return out


def pair_metrics(seat_rows, verdicts, metrics):
    """Return {(a, b): {jaccard, co_failure, shared}} with a < b.

    co_failure's denominator is the SHARED subject set, not every subject.
    With every subject as the denominator, two seats that never once looked at
    the same thing divide by a large number, score near zero, and read as
    beautifully independent -- which inverts the finding. An empty shared set
    is reported as None, and the count of None pairs goes on the screen so an
    unmeasurable panel cannot pass as a measured one.
    """
    failed = _refuted_subjects(seat_rows, verdicts)
    out = {}
    for left, right in itertools.combinations(sorted(metrics), 2):
        subjects_l = metrics[left]["subjects"]
        subjects_r = metrics[right]["subjects"]
        shared = subjects_l & subjects_r
        both_failed = failed.get(left, set()) & failed.get(right, set())
        out[(left, right)] = {
            "jaccard": jaccard(subjects_l, subjects_r),
            "shared": len(shared),
            "co_failure": (len(both_failed & shared) / len(shared)
                           if shared else None),
        }
    return out
