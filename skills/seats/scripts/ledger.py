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

import hashlib
import itertools
import json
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


def seat_metrics(seat_rows, verdicts, seats, others_subjects=None):
    """Return {seat_id: metrics} for every seat that landed.

    seats maps a seat id to its catalogue entry. A hole contributes no row at
    all: a seat that never ran is not a seat that asserted nothing, and the
    whole skill exists to keep those two apart.

    others_subjects, when given, is the subject set every row's uniqueness is
    measured against. The baseline uses this to compare against the panel's
    subjects (spec §3.10). Panel seats leave it None so uniqueness is against
    the other panel seats only; the baseline must not dilute a panel seat's
    unique_subject_rate.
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
        if others_subjects is not None:
            others = set(others_subjects)
        else:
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


def panel_subjects(metrics, *, assertion_capable_only=False):
    """Union of subjects across seat metrics rows.

    The single spelling of "the panel's subjects". Callers that score
    uniqueness against the panel (baseline unique_subject_rate) pass
    ``assertion_capable_only=True`` so seats whose rates print n/a do not
    dilute the comparison. The screen's subject count keeps the full union
    (capable and not): it describes coverage of the run, not a rate.
    """
    subjects = set()
    for data in metrics.values():
        if assertion_capable_only and not data.get("assertion_capable", True):
            continue
        subjects |= data.get("subjects") or set()
    return subjects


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


def wilson_interval(correct, total, alpha=0.05):
    """Wilson score interval for a binomial proportion.

    Ported from gossipcat packages/orchestrator/src/wilson-score.ts. Wilson
    rather than the normal-approximation z interval because a panel's n is
    tens and p is routinely 0 or 1, where the z interval collapses to a point
    and reports certainty it does not have.

    Two edges the source gets right and a rewrite drops:
      total == 0     -> (0.0, 1.0). No trials is no information, not p = 0.
      correct in {0, total} -> the interval still has width.

    The source ports Acklam's rational Phi-inverse. This does not: Python's
    statistics.NormalDist().inv_cdf is stdlib and exact to the last place, so
    copying an approximation would be strictly worse.
    """
    if total <= 0:
        return (0.0, 1.0)
    z = NormalDist().inv_cdf(1 - alpha / 2)
    n = float(total)
    phat = correct / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    margin = (z / denom) * ((phat * (1 - phat) / n
                             + z * z / (4 * n * n)) ** 0.5)
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def wilson_verdict(left, right):
    """'passed' if left is strictly above right, 'failed' if below, else pending.

    Overlap -- including touching at a single point -- is 'pending', which
    means "no advantage was shown", not "they are equal". The conservative
    default is the honest one: this number decides whether a panel beat a
    single seat, and a coin flip dressed as a win is the error that matters.

    left and right are (low, high) intervals from wilson_interval. Confidence
    lives there (its alpha argument); this function only compares intervals,
    so it carries no alpha of its own.
    """
    if left[0] > right[1]:
        return "passed"
    if left[1] < right[0]:
        return "failed"
    return "pending"


def load_answer_key(path):
    """Return (subject set, sha256 of the file's bytes).

    The digest goes in the ledger at dispatch time so the key cannot be edited
    after the results are read. A key that can change after the fact is not a
    key, it is a story.
    """
    with open(path, "rb") as handle:
        raw = handle.read()
    digest = hashlib.sha256(raw).hexdigest()
    items = json.loads(raw.decode("utf-8"))
    if not isinstance(items, list):
        raise ValueError(
            f"answer key must be a JSON list of assertions, "
            f"got {type(items).__name__}"
        )
    subjects = set()
    for index, item in enumerate(items):
        subject = subject_of(item)
        if subject is None:
            raise ValueError(
                f"answer key item {index} has no subject; it must be a "
                f"well formed assertion of one of the five types"
            )
        subjects.add(subject)
    return subjects, digest


def accuracy(seat_rows, verdicts, key_subjects):
    """Recall and precision against the answer key, by subject equality.

    A key item is CARRIED when some seat produced an assertion with the same
    subject and it verified held. Three consequences worth stating because
    each is a choice:

      - matching is subject equality only. Two seats quoting the same line in
        different words are the same finding; requiring text equality would
        make recall a measure of spelling.
      - asserting is not carrying. A refuted assertion on a key subject is a
        seat that looked in the right place and got it wrong.
      - precision's denominator is held assertions only. interpretive and
        unverifiable are excluded, because charging the panel for what the
        environment could not decide is charging it for someone else's fault.

    Precision's numerator is held ASSERTIONS whose subject is on the key, not
    distinct on-key subjects. Spec §3.4: both sides of the ratio are assertion
    counts. Duplication across seats is already measured by
    unique_subject_rate and pair_metrics; conflating it into precision made a
    fully correct panel score key_total/held_total.

    Subject equality is a coarse relation and the ledger says so beside the
    number: it is "looked at the same thing", not "said the same thing". The
    person writing the key owns keeping subjects from colliding.
    """
    held_subjects = set()
    held_total = 0
    held_on_key = 0
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "held":
                continue
            held_total += 1
            subject = subject_of((finding or {}).get("assertion"))
            if subject:
                held_subjects.add(subject)
                if subject in key_subjects:
                    held_on_key += 1
    carried = held_subjects & key_subjects
    return {
        "carried": len(carried),
        "key_total": len(key_subjects),
        "held_total": held_total,
        "recall": _rate(len(carried), len(key_subjects)),
        "precision": _rate(held_on_key, held_total),
    }


CLIFF_TOKENS = 200_000


def _fmt(value, width=5):
    """Format a rate, or n/a. None is n/a: an absent number, never 0.00."""
    if value is None:
        return "n/a".rjust(width)
    return f"{value:.2f}".rjust(width)


def _cost_line(seat_rows):
    costs = [r.get("cost_usd") for r in seat_rows]
    known = [c for c in costs if isinstance(c, (int, float))
             and not isinstance(c, bool)]
    if not known:
        return "cost: no seat was instrumented"
    total = sum(known)
    if len(known) == len(costs):
        return f"cost: ${total:.2f}"
    return (f"cost partial: {len(known)}/{len(costs)} instrumented "
            f"${total:.2f}")


def _cliff_line(seat_rows):
    """Report the one-sided token test. cliff yes is never reachable.

    The envelope's usage is summed across turns (reference/grok-json.md), and
    the grok-4.5 price cliff is per request. Cumulative under the threshold
    proves no request crossed it; cumulative over it proves nothing at all.
    Anything stronger would need the per-turn prompt sizes in the CLI's own
    log, which is out of scope here.
    """
    biggest, who = None, None
    for row in seat_rows:
        tokens = row.get("tokens") or {}
        value = tokens.get("input_tokens")
        if not isinstance(value, int) or isinstance(value, bool):
            continue
        if biggest is None or value > biggest:
            biggest, who = value, row.get("seat")
    if biggest is None:
        return "input_tokens: not instrumented"
    state = "no" if biggest < CLIFF_TOKENS else "unknown"
    return (f"input_tokens max {biggest / 1000:.0f}k ({who}) cliff {state}")


def _refuted_reason(detail):
    """One printable line explaining a refuted finding.

    Prefer actual, then reason. When both are absent (command_result exit
    mismatch carries only exit/stream/bytes), fall back to the fields the
    verdict does hold. Always collapse to a single line: text_at's actual is a
    source line that may contain a lone \\r, and str.splitlines() would then
    turn one row into two.
    """
    detail = detail or {}
    actual = detail.get("actual")
    if actual is None or actual == "":
        actual = detail.get("reason")
    if actual is None or actual == "":
        if "exit" in detail:
            actual = f"exit {detail['exit']}"
        else:
            actual = ""
    text = str(actual)
    # Collapse every line break (\\n, \\r, \\r\\n, and Unicode separators that
    # str.splitlines recognises) into a single space so one row stays one line.
    text = " ".join(text.splitlines())
    return text[:60]


def _seat_table_row(seat_id, data, runtime):
    """One line of the seats table. Shared by panel seats and the baseline."""
    types = data["types"]
    return (
        f"  {seat_id:<12} {data['findings']:>8}  "
        f"{_fmt(data['decidable_rate'])}  {_fmt(data['refuted_rate'])}  "
        f"{_fmt(data['unique_subject_rate'])}  "
        f"{types['text_at']}/{types['symbol']}/"
        f"{types['count_relation']}/{types['command_result']:<8}  "
        f"{runtime}"
    )


def render(run_id, mode, seat_rows, verdicts, metrics, pairs, holes,
           baseline=None, baseline_metrics=None, accuracy=None,
           baseline_comparison=None):
    """Return the screen for one run.

    The refuted section is fixed-size relative to the panel: every refuted
    finding prints as a row, and everything else is a count. The header's
    refuted number and the number of rows below it are the same number by
    construction -- the body rows are built first and the header uses
    len(rows). That is what makes "refuted 3" checkable against the three
    rows below it -- an earlier draft of this screen printed "refuted 3"
    above one row, and a summary that miscounts its own body is worse than
    no summary. The seat table grows one line per seat; the rest of the
    screen does not.

    Accuracy is printed in verifiable mode only. In judgment mode there is no
    key, so a precision figure would be a number with nothing behind it, and
    REFUSING to print it is the feature.

    baseline is the baseline row dict (or None). It is not a seat -- seats N/M
    ignores it -- but its metrics row sits in the same table (spec §3.11) and
    its cost_usd / tokens enter the cost and cliff lines (spend is the run's
    spend). baseline_comparison is the Wilson CI verdict (passed/failed/
    pending/n/a) in verifiable mode only; judgment mode leaves it None and
    prints nothing about beating the baseline. ``n/a`` means the baseline
    was a hole (dead worker), so no comparison is possible.
    """
    landed = [r for r in seat_rows if r.get("ok")]
    counts = {"held": 0, "refuted": 0, "interpretive": 0, "malformed": 0,
              "unverifiable": 0}
    for verdict in verdicts.values():
        # Guard matches seat_metrics: unknown prefixes are ignored, not a crash.
        # render is the last thing Task 13 prints; a KeyError here loses a whole
        # paid run after every seat has already returned.
        name = verdict.verdict.split(":", 1)[0]
        if name in counts and name != "refuted":
            counts[name] += 1

    # Build the refuted body first so the header count is structural: it cannot
    # disagree with what prints, even if a dead row carries a refuted verdict.
    refuted_rows = []
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "refuted":
                continue
            assertion = (finding or {}).get("assertion") or {}
            subject = subject_of(assertion) or "?"
            reason = _refuted_reason(verdict.detail)
            refuted_rows.append(
                f"  {seat_id:<12} {assertion.get('type', '?'):<14} "
                f"{subject:<28} → {reason}")
    counts["refuted"] = len(refuted_rows)

    # Full union: coverage of the run, including non-capable seats.
    subjects = panel_subjects(metrics, assertion_capable_only=False)

    # Spend is the run's spend: panel seats plus the baseline worker.
    cost_rows = list(seat_rows)
    if baseline is not None:
        cost_rows.append(baseline)

    hole_text = ", ".join(holes) if holes else "none"
    lines = [
        f"run {run_id}   mode {mode}   seats {len(landed)}/{len(seat_rows)}"
        f"   holes {hole_text}",
        f"subjects {len(subjects)} distinct | refuted {counts['refuted']}  "
        f"interpretive {counts['interpretive']}  "
        f"malformed {counts['malformed']}  "
        f"unverifiable {counts['unverifiable']}",
        f"{_cost_line(cost_rows)} | {_cliff_line(cost_rows)}",
    ]

    na_pairs = sum(1 for p in pairs.values() if p["co_failure"] is None)
    if pairs:
        lines.append(
            f"pairs {len(pairs)} | co-failure n/a on {na_pairs} "
            f"(no shared subject)")

    if mode == "verifiable" and accuracy is not None:
        lines.append(
            f"key {accuracy['key_total']} items | "
            f"recall {_fmt(accuracy['recall'])} "
            f"precision {_fmt(accuracy['precision'])} "
            f"(carried {accuracy['carried']}, subject match only)")
        if baseline_comparison is not None:
            lines.append(f"baseline comparison: {baseline_comparison}")

    lines.append("")
    lines.append("─ refuted ── 席が偽を主張した。最初にここを読む ──────────")
    if not refuted_rows:
        lines.append("  (none)")
    else:
        lines.extend(refuted_rows)

    lines.append("")
    lines.append("─ seats ───────────────────────────────────────────────")
    lines.append("  seat         findings  decid  refut  uniq   "
                 "types(t/s/c/x)  runtime")
    by_seat = {r.get("seat"): r for r in seat_rows}
    for seat_id in sorted(metrics):
        data = metrics[seat_id]
        lines.append(_seat_table_row(
            seat_id, data,
            by_seat.get(seat_id, {}).get("runtime", "?")))
    # Baseline is not a seat (seats N/M ignores it) but the row goes in the
    # same table with the same columns -- spec §3.11.
    if baseline is not None and baseline_metrics is not None:
        # baseline_metrics is keyed by the instance id (baseline#0).
        for seat_id, data in sorted(baseline_metrics.items()):
            lines.append(_seat_table_row(
                "baseline", data, baseline.get("runtime", "?")))

    return "\n".join(lines)
