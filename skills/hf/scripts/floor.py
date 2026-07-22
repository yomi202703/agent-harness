#!/usr/bin/env python3
"""The noise floor: drop what is measurably dead or stale, never what is off-topic.

    floor.py apply recs.json --today 2026-07-22 --out kept.json --stats floor.json

This runs after enumeration and before baking, and it touches no network. That
placement is the point: the API has no minimum-downloads parameter, and using
sort=downloads to stop early would give up the immutable cursor key, so the walk
takes everything and the floor is a pure function over the result. Moving the
line costs zero requests.

Two rules, both measured rather than chosen.

Modern models need 100 downloads in the 30-day window, or 3 likes, or to be less
than 30 days old. The grace period is not optional: only 61.1% of models aged
0-14 days reach 100 downloads against 74.8% at 15-60 days, so a bare threshold
deletes the freshest layer. Below the line, 598 models were sampled and the
contents were personal requants and one-off experiments; 424 of them had zero
likes.

Pre-2026 models have to still be in use: 1000 downloads or 10 likes. Creation
freshness and usage freshness disagree, and the disagreement is not marginal.
The two highest 30-day download counts in the worked pool are
yuhuili/EAGLE-LLaMA3.1-Instruct-8B (619,972, created 2025-03-10) and
yuhuili/EAGLE3-LLaMA3.1-Instruct-8B (395,881, created 2025-03-03), the EAGLE
authors' reference implementations. Switching the cut to lastModified does not
rescue them either; they were last touched 2025-09-19. The pre-2026 layer is
only 129 models, so the escape costs about 2.2% of the page.

`downloads` is the 30-day window. `downloadsAllTime` is deliberately unused: it
favours whatever has existed longest, which inverts the judgement being made.

A record whose `createdAt` is missing, null, or not a complete YYYY-MM-DD date
cannot have its age established, so it still gets dropped - the grace period
is a reward for being provably new, not a default - but it is reported under
its own reason, `unknown-date`, so the breakdown does not count it among
models that are provably old and unused.

The six constants live here and nowhere else. They came out of measurement; a
run does not get to move them, and an LLM never sets them.
"""
import argparse
import datetime
import json
import sys

EPOCH = "2026-01-01"        # below this a model has to prove it is still in use
LIVE_DOWNLOADS = 100
LIVE_LIKES = 3
GRACE_DAYS = 30
CLASSIC_DOWNLOADS = 1000
CLASSIC_LIKES = 10


def _day(value):
    s = (value or "")[:10]
    if len(s) != 10:
        return None
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        return None
    return s


def _age_days(created, today):
    try:
        a = datetime.date.fromisoformat(created)
        b = datetime.date.fromisoformat(today)
    except ValueError:
        return 10 ** 6
    return (b - a).days


def verdict(model, today):
    """(keep?, reason). reason is `kept`, `date-floor`, `liveness` or `unknown-date`."""
    created = _day(model.get("createdAt"))
    downloads = model.get("downloads") or 0
    likes = model.get("likes") or 0
    if created is None:
        return False, "unknown-date"
    if created < EPOCH:
        if downloads >= CLASSIC_DOWNLOADS or likes >= CLASSIC_LIKES:
            return True, "kept"
        return False, "date-floor"
    if (downloads >= LIVE_DOWNLOADS or likes >= LIVE_LIKES
            or _age_days(created, today) <= GRACE_DAYS):
        return True, "kept"
    return False, "liveness"


def apply_floor(records, today):
    kept = []
    stats = {"kept": 0, "dropped": 0, "by_reason": {}}
    for model in records:
        ok, reason = verdict(model, today)
        if ok:
            kept.append(model)
            stats["kept"] += 1
        else:
            stats["dropped"] += 1
            stats["by_reason"][reason] = stats["by_reason"].get(reason, 0) + 1
    return kept, stats


def cmd_apply(args):
    records = json.load(open(args.records, encoding="utf-8"))
    kept, stats = apply_floor(records, args.today)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(kept, fh, ensure_ascii=False)
    with open(args.stats, "w", encoding="utf-8") as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=1)
    print("kept %d / %d   dropped %d %s"
          % (stats["kept"], len(records), stats["dropped"], stats["by_reason"]))
    if stats["kept"] < 100:
        print("\nWARNING: under 100 models survive. The floor may be removing the "
              "topic rather than the noise. Show the unfiltered list too.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(required=True)
    a = sub.add_parser("apply", help="apply the noise floor to an enumerated set")
    a.add_argument("records")
    a.add_argument("--today", required=True, help="YYYY-MM-DD, for the grace period")
    a.add_argument("--out", required=True)
    a.add_argument("--stats", required=True)
    a.set_defaults(func=cmd_apply)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
