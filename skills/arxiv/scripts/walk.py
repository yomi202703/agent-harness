#!/usr/bin/env python3
"""Move a vault's sweep window backward one round at a time, arithmetically.

Only the dates move. A model asked to pick "the next window" re-derives the
frontier from whatever it can see in context and drifts; the frontier is already
written down, in the manifest `enumerate` emits and in the rounds this script
grows, so the calculation belongs here and never in a prompt. Today's date is
never consulted -- the walk is anchored to the watermark the sweep actually
observed, not to when the operator happens to run it.

    walk.py next VAULT_DIR [--step-days 1]
    walk.py record VAULT_DIR --since D --until D
    walk.py terms-input VAULT_DIR --out PREFIX

`next` proposes; `record` writes. They are separate so that a proposed window
that was never swept leaves no trace in the coverage proof. `record` exists
because the caller's dates are not trusted, so every one of its checks runs
against the vault's own evidence -- the watermark and the recorded rounds --
including the very first one, which has no earlier round to check against and is
the anchor for every round that follows.

The walk runs strictly backward, and the coverage proof rests on the windows
being disjoint, so `record` refuses a window overlapping one already recorded,
and a window newer than the frontier (which may overlap nothing yet still walks
the wrong way, past the watermark into days arxiv has not indexed).

Backward reach stops at REACH_DAYS before the watermark. The subject is AI, where
freshness is the point and a preprint several months old is no longer what the
owner is asking for, so the walk is given an explicit oldest day rather than
being left to run until some unrelated counter expires. That floor is measured
back from the watermark, never written as a calendar date: an absolute floor is
correct on the day it is typed and, left alone, quietly becomes permission to
reach a year back -- the exact failure it was added to prevent. The relative form
also holds under `--step-days`, which a round count cannot: 30 rounds meant 30
days at a stride of one and 210 at a stride of seven, so the reach moved whenever
the stride did. The floor bounds the number of rounds too, since the windows are
disjoint and at least a day wide, which is why no separate round cap remains.

What the proof needs is disjointness, not continuity, and this script only
guarantees the former: hand-recording 07-10 straight after 07-20 leaves
07-11..07-19 unswept forever. Following `next` never produces that gap.

Every refusal this script itself makes leaves by the same door: exit 2, with a
JSON object carrying a `stop` key on stdout. That covers the runtime refusals --
direction, the floor, overlap, an un-enumerated vault -- and malformed input too: a
bad `--since`, an unreadable manifest.json and a rounds.json missing a key are
all refusals, not crashes, because they arrive from the same untrusted caller.

Argparse's own exits are outside that guarantee and deliberately not wrapped: a
missing subcommand or a missing `--since` is a programming error in the caller,
a different layer from a refusal the walk hands down at runtime, and argparse's
exit 2 with usage on stderr is the right shape for it. So a non-zero exit from
this script has JSON on stdout whenever stderr is empty, and not otherwise.

Every day is walkable, weekends included: trawl cuts windows on `submittedDate`,
not on the announcement date, and submissions land every day. Verified against
the agent-experience corpus (2026-07-22) and against a live one-day `trawl
review` on 2026-07-19, a Sunday, which returned hits. No day in the swept span
was empty. There is no blank-day case to skip. Counts are deliberately not
quoted here: the corpus moves whenever the net widens, and a number frozen into
a docstring turns into a lie.
"""
import argparse, datetime, json, os, sys

# Four months, inclusive of the watermark day. Long enough that a weekly loop has
# somewhere to walk and that a question raised in spring is still reachable in
# summer; short enough that the walk cannot drift into a period whose answers the
# field has already moved past.
REACH_DAYS = 120


NOT_ENUMERATED = ("this vault has not been enumerated yet, so there is no point to "
                  "walk back from: %s carries neither a manifest watermark nor a "
                  "dated recs.json")


class Refused(Exception):
    """A refusal raised from inside a helper, turned into a `stop` by main().

    Malformed input used to escape as a bare traceback: exit 1, empty stdout.
    That is indistinguishable from a crash to the unattended caller this script
    is written for, and it landed on exactly the input class `record` exists to
    distrust -- a caller passing `07/19/2026` got a ValueError, not a refusal.
    """


def _stop(msg):
    """The single exit for every refusal: exit 2, JSON on stdout.

    One of these used to write a bare line to stderr and exit 1, which is the
    shape an unattended caller cannot see -- it parses stdout, finds it empty,
    and has to guess why.
    """
    print(json.dumps({"stop": msg}, ensure_ascii=False))
    return 2


def _load(path, what):
    # UnicodeDecodeError rides in on ValueError, not on OSError: a vault file
    # that is not text at all skipped both arms before it was named here.
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError) as e:
        raise Refused("%s is unreadable: %s (%s)" % (what, path, e))


def _write(path, doc, what):
    """Write JSON, turning an unwritable destination into a refusal.

    `terms-input --out` names a path the caller chose, so a missing directory is
    ordinary caller input rather than an internal fault, and it arrives on the
    same untrusted channel as everything else this script refuses.
    """
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)
    except OSError as e:
        raise Refused("cannot write %s: %s (%s)" % (what, path, e))


def _mapping(doc, what):
    if not isinstance(doc, dict):
        raise Refused("%s is malformed: expected an object, got %s"
                      % (what, type(doc).__name__))
    return doc


def _unwrap(doc, what, key):
    """The list inside a JSON document written either bare or wrapped under `key`.

    An unrecognised shape is refused rather than read as empty. Read as empty it
    was invisible in the worst place: `rounds.json` written `{"round": [...]}`
    counted zero rounds, and `record` then rewrote the file from scratch -- the
    coverage proof deleted by a typo, silently.
    """
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        if isinstance(doc.get(key), list):
            return doc[key]
        raise Refused("%s is malformed: expected a list, or an object with a `%s` "
                      "list; got an object with keys %s"
                      % (what, key, json.dumps(sorted(map(str, doc)), ensure_ascii=False)))
    raise Refused("%s is malformed: expected a list, got %s"
                  % (what, type(doc).__name__))


def _rounds_path(vault):
    return os.path.join(vault, "rounds.json")


def _read_rounds(vault):
    """Load rounds.json, refusing a shape the later date arithmetic would crash on.

    Validated here rather than at each use: `next` reads `since` and `record`
    reads `until`, so a file missing one key crashed in one command and not the
    other, and the traceback named a dict key rather than the file at fault.
    """
    path = _rounds_path(vault)
    if not os.path.exists(path):
        return []
    rounds = _unwrap(_load(path, "rounds.json"), "rounds.json", "rounds")
    for i, r in enumerate(rounds, 1):
        if not isinstance(r, dict):
            raise Refused("rounds.json entry %d is malformed: expected an object, got %s"
                          % (i, type(r).__name__))
        # `n` is checked because two refusal messages quote it. Validating only
        # the dates left the tamper check -- which exists solely to catch a
        # hand-edited ledger -- crashing on the commonest hand-edit of all.
        for key in ("n", "since", "until"):
            if key not in r:
                raise Refused("rounds.json entry %d has no `%s`: %s"
                              % (i, key, json.dumps(r, ensure_ascii=False)))
        for key in ("since", "until"):
            _day(r[key], "rounds.json entry %d `%s`" % (i, key))
    return rounds


def _day(s, what):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError) as e:
        raise Refused("%s is not a YYYY-MM-DD date: %s (%s)"
                      % (what, json.dumps(s, ensure_ascii=False, default=str), e))


def _published_days(recs):
    days = []
    for i, r in enumerate(recs, 1):
        if not isinstance(r, dict):
            raise Refused("recs.json entry %d is malformed: expected an object, got %s"
                          % (i, type(r).__name__))
        if r.get("published"):
            days.append(_day(r["published"], "recs.json entry %d `published`" % i))
    return sorted(days)


def _watermark(vault):
    """The newest day the sweep actually observed, with its provenance.

    `enumerate` writes it to manifest.json as `watermark` (null when the sweep
    returned nothing at all). Falling back to the newest `published` in recs.json
    keeps a vault that predates the manifest walkable, but the caller is told
    which source answered -- a watermark read off the records is only as complete
    as the last triage, and silently swapping one for the other would hide that.

    Returns (None, None) when neither source answers. That is not an internal
    error: it is a vault nobody has enumerated, and both commands refuse it.
    """
    manifest = os.path.join(vault, "manifest.json")
    if os.path.exists(manifest):
        wm = _mapping(_load(manifest, "manifest.json"), "manifest.json").get("watermark")
        if wm:
            return _day(wm, "manifest.json `watermark`"), "manifest"
    recs = os.path.join(vault, "recs.json")
    if os.path.exists(recs):
        # Unwrapped here too. `terms-input` peeled the dict form off recs.json
        # while this path fed the raw document to the record loop, so the one
        # file was read two different ways by the same script.
        days = _published_days(_unwrap(_load(recs, "recs.json"), "recs.json", "records"))
        if days:
            return days[-1], "recs"
    return None, None


def _floor(watermark):
    """The oldest day the walk may reach, inclusive.

    Inclusive on both ends, matching every other window in this line (trawl
    measures a span as `(until - since).days + 1`), so REACH_DAYS is the number of
    days reachable and not that number plus one.
    """
    return watermark - datetime.timedelta(days=REACH_DAYS - 1)


def _declared_since(vault):
    """The oldest day the original `enumerate` declared it swept, or None.

    Read from the manifest only, never from the records: `since` is what the
    sweep set out to cover, and a record-derived minimum would be the oldest
    paper that happened to match, which is a later day and would hand the walk
    days the sweep already holds.

    Absent for a vault with no manifest, and absent is not zero: the walk then
    falls back to the recorded rounds alone, which is where it started.
    """
    path = os.path.join(vault, "manifest.json")
    if not os.path.exists(path):
        return None
    since = _mapping(_load(path, "manifest.json"), "manifest.json").get("since")
    return _day(since, "manifest.json `since`") if since else None


def _names(source):
    """How a refusal names where the frontier came from.

    Without this a refusal said "the watermark" whichever source answered, so an
    operator bounced off a recs-derived frontier went to manifest.json and found
    nothing there to explain it.
    """
    return "manifest.json" if source == "manifest" else "recs.json fallback"


def _tampered(rounds, watermark, source):
    """The message for a ledger recording days past the watermark, or None.

    Every recorded `until` is <= the watermark in a sound vault -- that is what
    let it be recorded -- and the watermark only moves forward, so a round ahead
    of it means rounds.json was edited by hand.

    Both commands check it, and both name it, because the alternative is a walk
    that reports only symptoms. `record` refusing a poisoned proposal while
    `next` keeps handing one out leaves an operator watching a loop stall with
    nothing anywhere saying the ledger is the reason.
    """
    ahead = [r for r in rounds
             if _day(r["until"], "rounds.json `until`") > watermark]
    if not ahead:
        return None
    return ("tampered ledger: rounds.json records %s, past the watermark %s (from %s); "
            "the walk cannot proceed until the ledger is reconciled"
            % (", ".join("round %s (%s..%s)" % (r["n"], r["since"], r["until"])
                         for r in ahead),
               watermark.isoformat(), _names(source)))


def cmd_next(a):
    if a.step_days < 1:
        return _stop("--step-days must be at least 1, got %d" % a.step_days)
    rounds = _read_rounds(a.vault)
    # The watermark is resolved even when the proposal will come from the rounds,
    # because it is the only thing that can tell a sound ledger from a poisoned
    # one. This makes `next` refuse an un-enumerated vault whether or not rounds
    # exist, which is what `record` already did.
    watermark, source = _watermark(a.vault)
    if watermark is None:
        return _stop(NOT_ENUMERATED % a.vault)
    tampered = _tampered(rounds, watermark, source)
    if tampered:
        return _stop(tampered)
    floor = _floor(watermark)
    if rounds:
        # The oldest day ALREADY covered, which is not the oldest recorded round:
        # the original `enumerate` swept [manifest since, watermark] before any
        # round existed, and rounds.json knows nothing about it. Reading the
        # ledger alone, the walk spent round 2 on the day before the watermark and
        # crawled back through the sweep's own window -- 19 rounds of re-sweeping
        # already-enumerated days on the live vault, every one of them landing
        # records that dedup away to nothing. The ledger's stated justification,
        # that disjoint windows make each round a free addition, was only ever
        # true of the rounds against each other.
        covered = [_day(r["since"], "rounds.json `since`") for r in rounds]
        if (declared := _declared_since(a.vault)) is not None:
            covered.append(declared)
        until = min(covered) - datetime.timedelta(days=1)
        # The proposal came from the ledger, not the watermark, so its provenance
        # is not the watermark's. Only round 1 reports a source.
        announce = None
    else:
        # Round 1 stays anchored to the watermark on purpose, inside the swept
        # span though it is. arxiv announces on a delay, so the watermark day is
        # the one day the original sweep saw incompletely, and re-reaching it
        # costs a day of triage that dedups against the vault and can only add.
        until = watermark
        announce = source
    if until < floor:
        return _stop("reach floor %s passed: every day of the next window is older "
                     "than REACH_DAYS %d back from the watermark %s (from %s); the "
                     "walk ends here"
                     % (floor.isoformat(), REACH_DAYS, watermark.isoformat(),
                        _names(source)))
    # Clamped rather than refused, so the last window lands exactly ON the floor
    # instead of stopping short of it. Refusing the straddling window would leave
    # the days between the floor and the previous round unswept forever, and the
    # walk is disjoint, so nothing later comes back for them. Only a stride wider
    # than one day can straddle at all.
    since = max(until - datetime.timedelta(days=a.step_days - 1), floor)
    out = {"n": len(rounds) + 1, "since": since.isoformat(), "until": until.isoformat()}
    if announce == "recs":
        out["watermark_source"] = "recs"
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_record(a):
    since, until = _day(a.since, "--since"), _day(a.until, "--until")
    if since > until:
        return _stop("--since %s is later than --until %s" % (a.since, a.until))
    rounds = _read_rounds(a.vault)
    watermark, source = _watermark(a.vault)
    if watermark is None:
        # Refused rather than waved through, for the same reason `record` exists:
        # with no evidence of what the index actually holds there is nothing to
        # check the caller's dates against.
        return _stop(NOT_ENUMERATED % a.vault)
    # Before the request is judged, the thing it is judged against. The forward
    # check below only fires when the REQUEST is post-watermark, so a poisoned
    # round sitting in the ledger let a perfectly ordinary older window append to
    # it and inherit its corruption.
    tampered = _tampered(rounds, watermark, source)
    if tampered:
        return _stop(tampered)
    # Two refusals, because neither implies the other. Overlap is the one the
    # coverage proof needs: it reads the recorded windows as a partition of the
    # swept days, and re-recording a window breaks that while moving backward, so
    # a direction test waves it through.
    #
    # Direction is checked against the watermark ALONE, never against the
    # recorded rounds. Guarded by `if rounds:` it did nothing on the FIRST record
    # into a vault -- the one round that anchors the other 29 -- and widened to
    # max(newest recorded, watermark) it reopened the same hole from the other
    # side: one hand-edited `until` in rounds.json raised the anchor and the
    # remaining rounds walked days arxiv has not indexed. In a sound vault every
    # recorded `until` is already <= the watermark (that is what let it be
    # recorded), and the watermark only ever moves forward, so the max() can
    # differ from the watermark only when rounds.json has been tampered with --
    # exactly when deferring to it is pure harm. trawl names the same failure at
    # sweep.py:700-705.
    if until > watermark:
        return _stop("forward request: --until %s is later than the watermark %s "
                     "(from %s); the walk only runs backward"
                     % (until.isoformat(), watermark.isoformat(), _names(source)))
    # The floor belongs here, not only on `next`. rounds.json is the state and
    # `record` is what writes it, so a bound enforced on the proposal alone is one
    # that anyone stepping through by hand walks straight past -- the same reason
    # the round cap this replaced was checked in both commands.
    floor = _floor(watermark)
    if since < floor:
        return _stop("below the reach floor: --since %s is older than %s, REACH_DAYS "
                     "%d back from the watermark %s (from %s); the walk does not "
                     "reach past it"
                     % (since.isoformat(), floor.isoformat(), REACH_DAYS,
                        watermark.isoformat(), _names(source)))
    clash = [r for r in rounds
             if _day(r["since"], "rounds.json `since`") <= until
             and since <= _day(r["until"], "rounds.json `until`")]
    if clash:
        return _stop("overlapping request: %s..%s overlaps recorded %s"
                     % (since.isoformat(), until.isoformat(),
                        ", ".join("round %s (%s..%s)" % (r["n"], r["since"], r["until"])
                                  for r in clash)))
    entry = {"n": len(rounds) + 1, "since": since.isoformat(), "until": until.isoformat()}
    rounds.append(entry)
    _write(_rounds_path(a.vault), {"rounds": rounds}, "rounds.json")
    out = dict(entry)
    # Same contract as `next`: the fallback announces itself, so a frontier read
    # off the records is never mistaken for one the sweep proved.
    if source == "recs":
        out["watermark_source"] = "recs"
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_terms_input(a):
    """Lay the vault's accumulated pair out as the input `triage.py terms` reads.

    `terms` was run twice on the same vault: it proved two holes on 172 records
    and returned pure noise on 89. One round's window is far below that floor, so
    the probe is fed everything gathered so far, never the round that just
    finished. Output is candidates, never predicates.

    recs.json IS that accumulation -- every round's sweep merges into it -- so
    the pair passes through whole. Selecting it down to the recorded windows
    would shrink the set rather than grow it, which is the opposite of the point:
    the walk starts at the watermark and moves backward, so the recorded windows
    sit inside the original sweep's window and filtering on them drops the bulk
    of the corpus. rounds.json is provenance here -- reported, not applied.
    """
    # Both files are bare lists as trawl and triage write them today
    # (trawl.py:998 dumps the popped `records` list). The dict forms are unwrapped
    # symmetrically anyway: unwrapping one and not the other is the kind of
    # asymmetry that reads as intentional later and is not.
    recs = _unwrap(_load(os.path.join(a.vault, "recs.json"), "recs.json"),
                   "recs.json", "records")
    verdicts = _unwrap(_load(os.path.join(a.vault, "verdicts.json"), "verdicts.json"),
                       "verdicts.json", "verdicts")
    summary: dict[str, object] = {"rounds": len(_read_rounds(a.vault))}
    out_recs = a.out + "-recs.json"
    out_verdicts = a.out + "-verdicts.json"
    for path, doc in ((out_recs, recs), (out_verdicts, verdicts)):
        _write(path, doc, "the terms-input pair")
    summary.update({"records": len(recs), "verdicts": len(verdicts),
                    "recs_out": out_recs, "verdicts_out": out_verdicts})
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next", help="propose the next window, one step older than the oldest recorded one")
    n.add_argument("vault")
    n.add_argument("--step-days", type=int, default=1, help="window width in days")
    n.set_defaults(func=cmd_next)
    r = sub.add_parser("record", help="append a swept window to the vault's rounds.json")
    r.add_argument("vault")
    r.add_argument("--since", required=True, help="YYYY-MM-DD, inclusive")
    r.add_argument("--until", required=True, help="YYYY-MM-DD, inclusive")
    r.set_defaults(func=cmd_record)
    t = sub.add_parser("terms-input", help="lay the vault's accumulated pair out as input for `triage.py terms`")
    t.add_argument("vault")
    t.add_argument("--out", required=True, help="path prefix: writes PREFIX-recs.json and PREFIX-verdicts.json")
    t.set_defaults(func=cmd_terms_input)
    a = ap.parse_args()
    try:
        return a.func(a)
    except Refused as e:
        return _stop(str(e))


if __name__ == "__main__":
    sys.exit(main())
