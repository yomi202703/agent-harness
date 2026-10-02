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
import os
from statistics import NormalDist

import catalog
import verify

# A seat can assert about the tree if its catalogue tools reach the tree, and
# about the outside world (url_resolves) if it carries `web`. A seat with
# neither can produce none of the six types by design, and scoring it
# decidable_rate 0 would print "this seat is writing commentary" about correct
# work, which is the metric punishing the catalogue.
# The tree half is the catalogue's to define -- it owns the tools vocabulary --
# and rounds.py asks the same question when it decides whether a seat can be
# sent a plan diff. Two copies of the set would drift apart silently.
TREE_REACHING_TOOLS = catalog.TREE_REACHING_TOOLS
URL_TOOLS = frozenset({"web"})

TYPE_BUCKETS = ("text_at", "symbol", "count_relation", "command_result",
                "url_resolves")


def assertion_capable(seat):
    """True if the seat's tools can reach the root or the outside world."""
    tools = set(seat.tools)
    return bool(tools & TREE_REACHING_TOOLS) or bool(tools & URL_TOOLS)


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
    if kind == "url_resolves":
        url = assertion.get("url")
        return f"url:{url.strip()}" if isinstance(url, str) and url.strip() else None
    return None


def locus_of(assertion):
    """The finer relation `accuracy` scores against: the subject, plus the
    line range a `text_at` claims. Returns `(subject, lo, hi)`, or None.

    `subject_of` answers "did two seats look at the same thing", and for
    `text_at` -- 97 percent of every finding this machine has recorded -- it
    answers that at file resolution and throws the line away. Scoring recall
    on it made every recall number a coverage number wearing a discovery
    number's name: measured 2026-10-01 on the first verifiable-mode run
    (d-ah-20261001-181856, superseded by d-ah-20261001-200228), n=5 key items over 16 files, the panel and the
    baseline both scored recall 1.00 while their held assertions touched 14
    and 13 of those 16 files, and at that coverage hitting five named files is
    close to automatic. A hand re-score at line resolution put both at 4 of
    5, on the same four defects and the same miss, and that band is what
    d-ah-20261001-200228 rejected as not derivable; under `locus_of` the same
    saved results are panel 3 of 5 and baseline 1 of 5.

    Two relations rather than one finer relation, by owner ruling 2026-10-01.
    Making `subject_of` itself carry the line would make two seats quoting one
    defect two subjects, which its own docstring refuses because agreement
    would become a measure of spelling, and `pair_metrics`,
    `unique_subject_rate` and co-failure all read it -- so the number in every
    one of the 343 ledgers on this machine would change meaning after the
    fact. Splitting moves recall alone.

    The span comes from the key, never from a constant. A `text_at` carries
    `line` and optionally `line_end`, so a key item that spans a defect says
    so and one that does not is one line wide. A band of plus or minus N was
    the third option on the queue row and is not taken: N is derivable from
    nothing that was measured, and a key author who must state `line_end`
    states the defect's extent instead of inheriting a guess.

    `lo` and `hi` are None for the types whose subject already names the
    thing: `symbol` carries scope and token, `url` the url. `command` is the
    exception left alone -- its subject is the first two argv entries, which
    is coarse for the same reason `text_at:path` was, and n=12 command_result
    findings in the whole record is too few to shape a relation on.
    """
    subject = subject_of(assertion)
    if subject is None:
        return None
    if (assertion or {}).get("type") != "text_at":
        return (subject, None, None)
    line = assertion.get("line")
    if not isinstance(line, int) or isinstance(line, bool):
        return None
    end = assertion.get("line_end")
    if not isinstance(end, int) or isinstance(end, bool) or end < line:
        end = line
    return (subject, line, end)


def _loci_meet(a, b):
    """True if two loci name the same thing. Subjects must be equal; a line
    range must overlap one, because a seat quoting line 27 of a defect the key
    spans from 26 to 30 found that defect."""
    if a[0] != b[0]:
        return False
    if a[1] is None or b[1] is None:
        return a[1] is None and b[1] is None
    return a[1] <= b[2] and b[1] <= a[2]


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


def evidence_kinds(seat):
    """The assertion types this seat's tools can support, as capability names.

    `text_at` needs nothing but the file, so every seat has it and it never
    distinguishes one seat from another. The other three each rest on a tool:
    the searches (`symbol_present`, `symbol_absent`, `count_relation`) need
    `grep`, `command_result` is refused by verify.py for any seat outside
    COMMAND_SEATS, and `url_resolves` needs `web`.

    Named here rather than in plan.py because it is a statement about
    assertion types, which is this module's subject, and both the pre-run
    check and the post-run report have to read the same one.
    """
    tools = set(getattr(seat, "tools", ()) or ())
    kinds = {"text_at"}
    if "grep" in tools:
        kinds.add("symbol")
    if getattr(seat, "id", None) in verify.COMMAND_SEATS:
        kinds.add("command_result")
    if "web" in tools:
        kinds.add("url_resolves")
    return kinds


# What a capability name counts, in the `types` tally.
_CAPABILITY_COUNTS = {
    "symbol": ("symbol", "count_relation"),
    "command_result": ("command_result",),
    "url_resolves": ("url_resolves",),
}


def unused_capability(seat, types):
    """Capability names this seat was given and returned nothing from.

    A seat is handed `grep`, `web` or `shell` so it can settle a question the
    way a quoted line cannot -- by searching, by fetching, by running the
    thing. Whether it did was never looked at, and the record says it mostly
    did not. Measured 2026-10-01 over every ledger under
    ~/.claude/seats-rounds, n=3228 findings: 3137 are `text_at`, 97 percent.
    The four seats that carry `grep` produced n=1198 findings between them
    and not one search assertion. `execute`, whose entire reason to exist is
    running a command, produced 46 findings and no `command_result`. Only
    `outside` used what it was given, 72 of its 74.

    This is not a hole: the seat ran and its findings are real. It is the
    narrower fact that the panel paid for a capability and got a reading it
    could have had from a `read`-only seat. This used to say that is why four
    seats scored what one unwithheld worker scored; that reading is withdrawn
    (d-ah-20261001-181856, superseded by d-ah-20261001-200228), and under
    `locus_of` the panel scored 3 of 5 against the baseline's 1 of 5 at n=5,
    which settles nothing either way. Reported so the next panel's composition is
    chosen against what seats do rather than what their catalogue row says
    they can do.

    `text_at` is never reported: every seat has it and a seat that used only
    it is exactly the case this names.
    """
    counts = types or {}
    out = []
    for kind in sorted(evidence_kinds(seat) - {"text_at"}):
        fields = _CAPABILITY_COUNTS.get(kind, ())
        if not any(counts.get(f) or 0 for f in fields):
            out.append(kind)
    return out


def seat_metrics(seat_rows, verdicts, seats, others_subjects=None):
    """Return {seat_id: metrics} for every seat that landed.

    seats maps a seat id to its catalogue entry. A hole contributes no row at
    all: a seat that never ran is not a seat that asserted nothing, and the
    whole skill exists to keep those two apart.

    others_subjects, when given, is the subject set every row's uniqueness is
    measured against. The baseline uses this to compare against the panel's
    subjects (spec §3.10). Panel seats leave it None so uniqueness is against
    the other panel seats only; the baseline must not dilute a panel seat's
    unique_subject_rate. uniq is the share of a seat's subjects no other seat
    named, so five readers of one small file legitimately all read 0.00 while
    pairs still differ.
    """
    subjects_by_seat = {}
    # Per-type subject sets so unique_subject_rate can be reported overall
    # and by type (spec §3.2): type mix moves the overall number, and the
    # by-type rates are what make a type-skewed seat readable.
    subjects_by_seat_type = {}
    raw = {}

    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        counts = {"held": 0, "refuted": 0, "interpretive": 0, "malformed": 0,
                  "unverifiable": 0}
        types = {name: 0 for name in TYPE_BUCKETS}
        subjects = set()
        subjects_by_type = {name: set() for name in TYPE_BUCKETS}
        findings = _findings_of(row)

        for index, finding in enumerate(findings):
            assertion = (finding or {}).get("assertion")
            bucket = _bucket(assertion)
            if bucket:
                types[bucket] += 1
            subject = subject_of(assertion)
            if subject:
                subjects.add(subject)
                if bucket:
                    subjects_by_type[bucket].add(subject)
            verdict = verdicts.get((seat_id, index))
            if verdict is None:
                continue
            name = verdict.verdict.split(":", 1)[0]
            if name in counts:
                counts[name] += 1

        subjects_by_seat[seat_id] = subjects
        subjects_by_seat_type[seat_id] = subjects_by_type
        cost = row.get("cost_usd")
        raw[seat_id] = {"counts": counts, "types": types,
                        "subjects": subjects,
                        "subjects_by_type": subjects_by_type,
                        "findings": len(findings),
                        # Carried here and not read from `row` below: the
                        # metrics loop iterates `raw`, where `row` is whatever
                        # the row loop left behind -- which is the last seat's.
                        "cost_usd": (cost if isinstance(cost, (int, float))
                                     and not isinstance(cost, bool) else None)}

    out = {}
    for seat_id, data in raw.items():
        counts = data["counts"]
        total = data["findings"]
        decidable = counts["held"] + counts["refuted"]
        if others_subjects is not None:
            others = set(others_subjects)
            # When uniqueness is measured against a supplied set (baseline vs
            # panel), the by-type rates use the same set: type of the other
            # side is not recovered from a flat subject union.
            others_by_type = {name: set(others_subjects)
                              for name in TYPE_BUCKETS}
        else:
            others = set()
            others_by_type = {name: set() for name in TYPE_BUCKETS}
            for other_id, other in subjects_by_seat.items():
                if other_id != seat_id:
                    others |= other
            for other_id, by_type in subjects_by_seat_type.items():
                if other_id == seat_id:
                    continue
                for name in TYPE_BUCKETS:
                    others_by_type[name] |= by_type[name]

        # uniq is the share of a seat's subjects no other seat named, so five
        # readers of one small file legitimately all read 0.00 while pairs
        # still differ.
        unique = data["subjects"] - others
        unique_by_type = {}
        for name in TYPE_BUCKETS:
            mine = data["subjects_by_type"][name]
            unique_by_type[name] = _rate(
                len(mine - others_by_type[name]), len(mine))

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
            "unused_capability": (
                unused_capability(seat, data["types"])
                if seat is not None else []),
            "refuted_rate": _rate(counts["refuted"], decidable),
            "decidable_rate": _rate(decidable, total),
            "malformed_rate": _rate(counts["malformed"], total),
            "unique_subject_rate": _rate(len(unique), len(data["subjects"])),
            "unique_subject_rate_by_type": unique_by_type,
            # None when the runtime did not price this seat. Beside the
            # findings count rather than in a section of its own, because the
            # question a reader brings to this row is findings per dollar.
            "cost_usd": data["cost_usd"],
        }
        if not capable:
            for key in ("refuted_rate", "decidable_rate", "malformed_rate",
                        "unique_subject_rate"):
                metrics[key] = None
            metrics["unique_subject_rate_by_type"] = {
                name: None for name in TYPE_BUCKETS}
        out[seat_id] = metrics
    return out


def panel_subjects(metrics):
    """Union of subjects across seat metrics rows.

    The single spelling of "the panel's subjects". One rule for the whole
    seats table (spec §3.11): uniqueness and the screen's distinct-subject
    count both measure against the full union, capable seats or not. Called
    from dispatch (baseline unique_subject_rate) and render (header count).
    """
    subjects = set()
    for data in metrics.values():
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


def _decidable_subjects(seat_rows, verdicts):
    """{seat_id: {subject}} where some finding on it got a decidable verdict.

    Decidable means the verifier reached an answer about the assertion: `held`
    or `refuted`. `unverifiable:*` and `malformed:*` are not answers about the
    tree -- the first says the check could not run, the second that the
    assertion was not well formed enough to run it -- and `interpretive` is a
    finding with no assertion at all.
    """
    out = {}
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        decided = set()
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict not in ("held", "refuted"):
                continue
            subject = subject_of((finding or {}).get("assertion"))
            if subject:
                decided.add(subject)
        out[seat_id] = decided
    return out


def pair_metrics(seat_rows, verdicts, metrics):
    """Return {(a, b): {jaccard, co_failure, shared, decidable}} with a < b.

    co_failure's denominator is the shared subjects on which BOTH seats got a
    decidable verdict, not every shared subject. With every subject as the
    denominator, two seats that never once looked at the same thing divide by
    a large number, score near zero, and read as beautifully independent --
    which inverts the finding. Restricting to the shared set fixed that and
    left a quieter version of the same error: a shared subject nobody could
    check still sits in the denominator, so a pair whose every assertion came
    back `unverifiable:out_of_scope` scored `shared: 1, co_failure: 0.00` and
    read as a pair that agreed and was right, when nothing about it had been
    checked at all. Measured 2026-10-01 over every loop directory under
    ~/.claude/seats-rounds, n=20 loops and 2611 verdicts: 1232 are
    `unverifiable` and 131 `malformed`, so 52% of the record cannot support a
    co-failure number and used to supply one.

    An empty decidable set is reported as None, and the count of None pairs
    goes on the screen so an unmeasurable panel cannot pass as a measured one.
    `shared` and `decidable` are both reported, because their gap is the one
    number that says how much of the overlap was checkable.
    """
    failed = _refuted_subjects(seat_rows, verdicts)
    decided = _decidable_subjects(seat_rows, verdicts)
    out = {}
    for left, right in itertools.combinations(sorted(metrics), 2):
        subjects_l = metrics[left]["subjects"]
        subjects_r = metrics[right]["subjects"]
        shared = subjects_l & subjects_r
        both_decidable = shared & decided.get(left, set()) & decided.get(right, set())
        both_failed = failed.get(left, set()) & failed.get(right, set())
        out[(left, right)] = {
            "jaccard": jaccard(subjects_l, subjects_r),
            "shared": len(shared),
            "decidable": len(both_decidable),
            "co_failure": (len(both_failed & both_decidable) / len(both_decidable)
                           if both_decidable else None),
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


def key_size_for_separation(left_rate, right_rate, alpha=0.05, limit=1000):
    """Smallest key size at which these two rates would stop overlapping.

    `wilson_verdict` answers pending when the intervals touch. That is the
    honest answer and a dead end: it says nothing was shown, not what would
    show it, and a run that ends there teaches the next run nothing. With the
    rates fixed at what the two sides actually produced, the only free
    variable is the key's length, so the question has an arithmetic answer.

    Returns that length, or None when nothing up to `limit` separates them --
    equal rates, or rates so close that no key this apparatus would be given
    decides between them.

    It assumes both sides keep the rates they showed and that one key serves
    both, which is how a run is scored. It is a target for the next key, never
    a claim about this one. Measured 2026-10-01: recall 0.60 against 0.20 over
    a 5-item key reads pending, and first separates at 24 items.

    The counts handed to `wilson_interval` are the rates times n and are NOT
    rounded to whole findings, which looks wrong and is the load-bearing
    choice. Rounding makes the search non-monotone: at 0.60 against 0.20 the
    rounded counts separate at 21 and 22, go back to pending at 23 and 24,
    and separate again from 25 on, because round() moves the rates apart at
    some n and together at others. A target of 21 that a 23-item key fails is
    worse than no target. With the rates held exact the interval width falls
    as 1/sqrt(n) for both sides, so the first n that separates is the
    threshold it looks like.
    """
    if left_rate is None or right_rate is None:
        return None
    for total in range(1, limit + 1):
        left = wilson_interval(left_rate * total, total, alpha)
        right = wilson_interval(right_rate * total, total, alpha)
        if wilson_verdict(left, right) != "pending":
            return total
    return None


def load_answer_key(path):
    """Return (locus set, sha256 of the file's bytes).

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
    loci = set()
    for index, item in enumerate(items):
        locus = locus_of(item)
        if locus is None:
            raise ValueError(
                f"answer key item {index} has no locus; it must be a "
                f"well formed assertion of one of the five types, and a "
                f"text_at needs an integer line"
            )
        loci.add(locus)
    return loci, digest


def accuracy(seat_rows, verdicts, key_loci):
    """Recall against the answer key, by locus, and two counts beside it.

    `key_loci` is what `load_answer_key` returns: a set of `locus_of` triples.
    A key item is CARRIED when some seat produced an assertion whose locus
    meets it -- same subject, and for a `text_at`, a line range that overlaps
    -- and it verified held. Four consequences worth stating because each is a
    choice:

      - matching is by locus, not by text. Two seats quoting the same line in
        different words are the same finding; requiring text equality would
        make recall a measure of spelling.
      - matching is by locus, not by subject. `subject_of` is the agreement
        relation and stays coarse on purpose, so recall borrowed a key that
        counted files (locus_of, and the row that filed it).
      - asserting is not carrying. A refuted assertion on a key locus is a
        seat that looked in the right place and got it wrong.
      - held_on_key is a COUNT and there is no precision figure. That is
        the finding, not an omission. An answer key lists what MUST be
        found; it does not list everything true in the paths in scope. So a
        held assertion meeting no key locus is not an error, and
        held_on_key / held_total measures the key's length rather than the
        panel's aim. Measured 2026-10-01 on the only verifiable run this
        machine has, n=5 key items against 115 held assertions: the ratio's
        ceiling was 0.04, it printed 0.06, and it read as a panel that was
        6 percent right. The quantity that does say whether an assertion was
        right needs no key at all and is already per seat: refuted_rate,
        refuted over held plus refuted.
      - held_on_key counts ASSERTIONS, not distinct on-key loci, so it stays
        readable beside held_total. Duplication across seats is measured by
        unique_subject_rate and pair_metrics, which is where it belongs.
      - interpretive and unverifiable findings enter neither count. Charging
        the panel for what the environment could not decide is charging it
        for someone else's fault.

    The person writing the key owns keeping its loci from colliding, and now
    owns stating each defect's extent with `line_end` where it spans lines.
    """
    key = tuple(key_loci)
    held_total = 0
    held_on_key = 0
    carried = set()
    for row in seat_rows:
        if not row.get("ok"):
            continue
        seat_id = row.get("seat")
        for index, finding in enumerate(_findings_of(row)):
            verdict = verdicts.get((seat_id, index))
            if verdict is None or verdict.verdict != "held":
                continue
            held_total += 1
            locus = locus_of((finding or {}).get("assertion"))
            if locus is None:
                continue
            met = [item for item in key if _loci_meet(locus, item)]
            if met:
                held_on_key += 1
                carried.update(met)
    return {
        "carried": len(carried),
        "key_total": len(key),
        "held_total": held_total,
        "recall": _rate(len(carried), len(key)),
        "held_on_key": held_on_key,
    }


CLIFF_TOKENS = 200_000


def _fmt(value, width=5):
    """Format a rate, or n/a. None is n/a: an absent number, never 0.00."""
    if value is None:
        return "n/a".rjust(width)
    return f"{value:.2f}".rjust(width)


def cost_record(seat_rows):
    """What this run cost, per seat and in total, for the ledger record.

    The money was already on disk and out of reach. `ledger.json`'s `seats`
    field held every per-seat metric except this one, so a later session
    reading the artefact could see how many findings a seat produced and not
    what it was paid: measured 2026-10-02 over the n=298 ledgers on this
    machine, not one carries a cost key under any spelling. The launcher knew
    all along -- the per-seat result files and `rounds.json` both record
    `cost_usd`, and across the 1273 seat-rounds in the loop records 457 are
    priced and sum to $1069.05.

    A hole is included. A seat that died still cost whatever it spent before
    dying, and a cost record that counts only the seats that answered reports
    the run as cheaper than it was. `seat_metrics` skips a hole by design --
    there are no findings to summarise -- so this walks the rows itself.

    None for a seat the runtime did not price, and `total_usd` is None only
    when no seat was priced at all: a partial total is a real number about
    part of the run, and `instrumented` beside it says which part.
    """
    by_seat = {}
    for row in seat_rows:
        cost = row.get("cost_usd")
        by_seat[row.get("seat")] = (
            cost if isinstance(cost, (int, float))
            and not isinstance(cost, bool) else None)
    known = [c for c in by_seat.values() if c is not None]
    return {
        "total_usd": sum(known) if known else None,
        "instrumented": len(known),
        "seats": len(by_seat),
        "by_seat": by_seat,
    }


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
    the price cliff is per request. Cumulative under the threshold proves no
    request crossed it; cumulative over it proves nothing at all. Anything
    stronger would need the per-turn prompt sizes in the CLI's own log, which
    is out of scope here.

    The quantity bounded is input_tokens PLUS cached_input_tokens. It used to
    be input_tokens alone, and that breaks the one-sided guarantee the whole
    line rests on: the bound has to be an upper bound on a single request's
    prompt, and on a provider that reports cache reads outside input_tokens
    the fresh count is not one. A resumed seat is exactly where this bites,
    because resuming is what puts most of the prompt in the cache -- the
    audit loop resumes every seat it can (rounds.py), so the seats whose
    prompts are largest are the ones whose figure was smallest.

    The two providers do not agree on whether input_tokens already contains
    the cached reads, and nothing in this file can tell which convention a row
    followed. Summing is the conservative choice under both: where the counts
    are disjoint the sum is exact, and where cached is a subset of input the
    sum overstates -- and overstating keeps "under the threshold" true. The
    one thing it must not do is silently measure half the prompt. A row with
    no cached figure at all is counted as it stands and the line says so,
    because there the bound is not guaranteed and a reader has to know.
    """
    biggest, who = None, None
    cached_missing = False
    for row in seat_rows:
        tokens = row.get("tokens") or {}
        fresh = tokens.get("input_tokens")
        if not isinstance(fresh, int) or isinstance(fresh, bool):
            continue
        cached = tokens.get("cached_input_tokens")
        if isinstance(cached, bool) or not isinstance(cached, int):
            cached_missing = True
            cached = 0
        value = fresh + cached
        if biggest is None or value > biggest:
            biggest, who = value, row.get("seat")
    if biggest is None:
        return "input_tokens: not instrumented"
    state = "no" if biggest < CLIFF_TOKENS else "unknown"
    note = "; a seat reported no cache figure, so this is not an upper bound" if cached_missing else ""
    return (f"prompt_tokens max {biggest / 1000:.0f}k ({who}, input+cached) "
            f"cliff {state}{note}")


def _refuted_reason(detail):
    """One printable line explaining a refuted finding.

    Prefer actual, then reason. When both are absent, fall back to the fields
    the verdict does hold: command_result's exit, symbol_*'s match_count and
    first hit, count_relation's observed count against the asserted relation.
    Always collapse to a single line: text_at's actual is a source line that
    may contain a lone \\r, and str.splitlines() would then turn one row into
    two. Cap at 60 so a long source line cannot push the screen wider than
    the rest of the table.
    """
    detail = detail or {}
    actual = detail.get("actual")
    if actual is None or actual == "":
        actual = detail.get("reason")
    if actual is None or actual == "":
        if "exit" in detail:
            actual = f"exit {detail['exit']}"
        elif "status" in detail and "url" in detail:
            actual = f"status {detail['status']}"
        elif "symbol" in detail and "match_count" in detail:
            # symbol_present refuted at 0; symbol_absent refuted at N>0.
            hits = detail.get("hits") or []
            first = f" @ {hits[0]}" if hits else ""
            actual = (f"{detail['symbol']}: {detail['match_count']} matches"
                      f"{first}")
        elif "match_count" in detail and "relation" in detail:
            actual = (f"{detail['match_count']} not "
                      f"{detail['relation']} {detail.get('value')}")
        else:
            actual = ""
    text = str(actual)
    # Collapse every line break (\\n, \\r, \\r\\n, and Unicode separators that
    # str.splitlines recognises) into a single space so one row stays one line.
    text = " ".join(text.splitlines())
    return text[:60]


# Longest catalogue id is "completeness" (12); instance ids reach
# completeness#11 under MAX_INSPECT=12. Width must fit that so later columns
# do not shift when the ordinal hits two digits.
SEAT_ID_WIDTH = 16


def _seat_table_row(seat_id, data, runtime, resolved_model=None):
    """One line of the seats table. Shared by panel seats and the baseline.

    runtime is what the catalogue asked for; resolved_model is what the CLI
    said answered. Printed side by side rather than merged, because the two
    disagreeing is the finding: a panel read as one model's opinions while a
    seat quietly drew another is what this column exists to make visible.

    A launcher that reports no receipt prints "-" rather than nothing. An
    omitted value cannot be told from an unmeasured one, and refusing that
    distinction is the whole point of the column.
    """
    types = data["types"]
    return (
        f"  {seat_id:<{SEAT_ID_WIDTH}} {data['findings']:>8}  "
        f"{_fmt(data['decidable_rate'])}  {_fmt(data['refuted_rate'])}  "
        f"{_fmt(data['unique_subject_rate'])}  "
        f"{types['text_at']}/{types['symbol']}/"
        f"{types['count_relation']}/{types['command_result']}/"
        f"{types['url_resolves']:<6}  "
        f"{runtime:<6} {resolved_model or '-'}"
    )


def _environment_lines(environment):
    """Header lines for a runtime's resolved environment, one per root.

    Prints nothing when environment is None: no runtime that reports its own
    configuration ran, so nothing was attempted, and a line saying so would be
    noise on every run made up of runtimes that cannot report.
    An attempted capture that failed does print -- that is a fact about this
    run, and silence would make it read like the clean case.

    An untrusted folder makes repo-side deny rules inert while the launch
    command still shows them, so false is spelled out rather than abbreviated.
    No false has been observed on this machine (2026-08-13), which is why the
    line prints the flag rather than interpreting it.
    """
    if not isinstance(environment, dict) or not environment:
        return []
    lines = []
    for root in sorted(environment):
        env = environment[root] or {}
        where = os.path.basename(os.path.normpath(root)) or root
        if env.get("error"):
            lines.append(f"env {where}: unobserved ── {env['error']}")
            continue
        loaded = env.get("permissions_loaded")
        sources = env.get("permissions_sources")
        skipped = env.get("permissions_skipped")
        trusted = env.get("project_trusted")
        if trusted is True:
            trust = "trusted"
        elif trusted is False:
            trust = "UNTRUSTED (repo-side deny rules inert)"
        else:
            trust = "trust unknown"
        rules = f"rules {loaded if loaded is not None else '?'} loaded"
        if sources is not None:
            # "named", never "from": inspect's sources list is measured to be
            # incomplete. See the inspector in the runtime's launcher.
            # Phrasing this as
            # "from 1 file" would assert a provenance the field does not have.
            rules += f" ({len(sources)} source"
            rules += "" if len(sources) == 1 else "s"
            rules += " named)"
        if skipped:
            rules += f", {len(skipped)} skipped"
        lines.append(
            f"env {where}: {env.get('runtime') or '?'} "
            f"{env.get('version') or '?'} | "
            f"{trust} | {rules}"
        )
    return lines


def render(run_id, mode, seat_rows, verdicts, metrics, pairs, holes,
           baseline=None, baseline_metrics=None, accuracy=None,
           baseline_comparison=None, environment=None,
           baseline_resolves_at=None):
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
    key, so recall would be a number with nothing behind it, and REFUSING to
    print it is the feature. Precision is printed in NEITHER mode: it is not a
    figure a key of things-that-must-be-found can carry, and `accuracy` says
    why at length.

    baseline_resolves_at is the key length at which this run's two recall
    rates would separate (`key_size_for_separation`), printed only beside a
    pending comparison. A pending verdict with no number next to it is where
    an operator stops; with one, the next key has a size.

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
                f"  {seat_id:<{SEAT_ID_WIDTH}} "
                f"{assertion.get('type', '?'):<14} "
                f"{subject:<28} → {reason}")
    counts["refuted"] = len(refuted_rows)

    # Full union: coverage of the run, including non-capable seats.
    subjects = panel_subjects(metrics)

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
    lines.extend(_environment_lines(environment))

    na_pairs = sum(1 for p in pairs.values() if p["co_failure"] is None)
    if pairs:
        lines.append(
            f"pairs {len(pairs)} | co-failure n/a on {na_pairs} "
            f"(no shared subject)")

    if mode == "verifiable" and accuracy is not None:
        lines.append(
            f"key {accuracy['key_total']} items | "
            f"recall {_fmt(accuracy['recall'])} "
            f"(carried {accuracy['carried']} by locus) | "
            f"on key {accuracy['held_on_key']} of "
            f"{accuracy['held_total']} held assertions")
        lines.append(
            "  no precision: the key lists what must be found, not "
            "everything true, so a held assertion off it is not an error "
            "── read refuted/decidable per seat for aim")
        if baseline_comparison is not None:
            line = f"baseline comparison: {baseline_comparison}"
            if baseline_comparison == "pending" and baseline_resolves_at:
                line += (f" | at these rates a {baseline_resolves_at}-item "
                         f"key decides it")
            lines.append(line)

    lines.append("")
    lines.append("─ refuted ── 席が偽を主張した。最初にここを読む ──────────")
    if not refuted_rows:
        lines.append("  (none)")
    else:
        lines.extend(refuted_rows)

    unused_lines = _unused_capability_block(metrics, baseline_metrics)
    if unused_lines:
        lines.append("")
        lines.extend(unused_lines)

    lines.append("")
    lines.append("─ seats ───────────────────────────────────────────────")
    # Header width matches SEAT_ID_WIDTH so columns line up with the rows.
    lines.append(f"  {'seat':<{SEAT_ID_WIDTH}} {'findings':>8}  "
                 f"decid  refut  uniq   types(t/s/c/x/u) runtime model ran")
    by_seat = {r.get("seat"): r for r in seat_rows}
    for seat_id in sorted(metrics):
        data = metrics[seat_id]
        row = by_seat.get(seat_id, {})
        lines.append(_seat_table_row(
            seat_id, data, row.get("runtime", "?"),
            row.get("resolved_model")))
    # Baseline is not a seat (seats N/M ignores it) but the row goes in the
    # same table with the same columns -- spec §3.11.
    if baseline is not None and baseline_metrics is not None:
        # baseline_metrics is keyed by the instance id (baseline#0).
        for seat_id, data in sorted(baseline_metrics.items()):
            lines.append(_seat_table_row(
                "baseline", data, baseline.get("runtime", "?"),
                baseline.get("resolved_model")))

    # By-type unique_subject_rate does not fit the seats row without shifting
    # the pinned columns (§3.10 / §3.11). Spec's own remedy is a second block.
    type_lines = _unique_by_type_block(metrics, baseline_metrics)
    if type_lines:
        lines.append("")
        lines.extend(type_lines)

    return "\n".join(lines)


def _unused_capability_block(metrics, baseline_metrics=None):
    """One line per seat that was given a capability and returned nothing from it.

    Prints nothing when every seat used what it carried, so a healthy panel
    costs no screen. It sits directly under the refuted section because it
    answers the next question that section raises: a panel whose findings are
    all quoted lines has nothing to be refuted about, and that reads as a
    clean run rather than as four readers doing one reader's job.
    """
    combined = dict(metrics or {})
    for seat_id, data in (baseline_metrics or {}).items():
        combined.setdefault("baseline", data)
    rows = []
    for seat_id in sorted(combined):
        unused = (combined[seat_id] or {}).get("unused_capability") or []
        if unused:
            rows.append(f"  {seat_id:<{SEAT_ID_WIDTH}} carried but never "
                        f"asserted: {', '.join(unused)}")
    if not rows:
        return []
    return ["─ unused capability ── 道具を渡したのに使わなかった席 ──────",
            *rows]


def _unique_by_type_block(metrics, baseline_metrics=None):
    """Second block: unique_subject_rate by assertion type (spec §3.2)."""
    rows = []
    combined = dict(metrics)
    if baseline_metrics:
        for seat_id, data in baseline_metrics.items():
            # Render under the same label the seats table uses.
            combined.setdefault("baseline", data)
    for seat_id in sorted(combined):
        data = combined[seat_id]
        by_type = data.get("unique_subject_rate_by_type") or {}
        if not by_type:
            continue
        parts = []
        for name in TYPE_BUCKETS:
            short = {"text_at": "t", "symbol": "s",
                     "count_relation": "c", "command_result": "x",
                     "url_resolves": "u"}[name]
            parts.append(f"{short}={_fmt(by_type.get(name))}")
        rows.append(
            f"  {seat_id:<{SEAT_ID_WIDTH}} uniq-by-type  " + " ".join(parts))
    if not rows:
        return []
    return ["─ unique by type ─────────────────────────────────────", *rows]
