#!/usr/bin/env python3
"""Walk each approved arm to exhaustion and record exactly what that proves.

    enumerate.py sweep --arms arms.json --live live.json --out recs.json \
        --manifest manifest.json
    enumerate.py lineage recs.json --out lineage.json

The cursor running out proves that this arm is complete. It does not prove that
the topic is covered, and the manifest is written the way it is so that nothing
downstream can quietly upgrade the first claim into the second. Arms are seven
or so voluntary strings in an unmoderated label space, not a partition of
anything, and absence is only claimable over a partition.

Measured cost of blurring the two: the tag-arm union for speculative decoding
holds 1727 models and excludes yuhuili/EAGLE-LLaMA3.1-Instruct-8B (619,972
downloads) and yuhuili/EAGLE3-LLaMA3.1-Instruct-8B (395,881), the EAGLE authors'
own reference checkpoints, whose tags are pytorch, llama, three arxiv: ids and a
license. The union's own top model has 24,460. That is why `filter=arxiv:<id>`
is a second arm class and why a run without one is flagged single_instrument.

An arm that comes back empty is a hard stop: a typo'd tag returns HTTP 200 with
an empty array, so it reads as "nothing does this" instead of as a mistake. That
guard is weak on its own, though, because a case variant returns nonzero-but-
wrong; the neighbourhood probe in mine.py is the real defence. An empty arm list
stops the run for the same reason: it bakes a complete-looking report of nothing.

Two guards protect the expensive part. Given the approval sheet's measured live
counts (`--live`), an approved set over MAX_APPROVED is refused before a single
request, which is the plan's Phase 2 escape from a `text-generation`-sized arm.
And a walk that dies partway - a rate limit, a 5xx, an arm that turns out to be
unwalkable - hands back what it had rather than discarding it; the caller writes
those records with the manifest marked partial and exits non-zero, so a short
sweep can never be mistaken downstream for a complete one.

A record is stored as the first arm that returned it saw it: later arms that
return the same model id contribute only their tag to `_arms`, and no field on
the stored row is ever refreshed or merged with the later copy. Each arm's
`unique` count is likewise a property of arm order, not of the tag alone: it
counts only the records not already produced by an earlier arm in the list, so
reordering `arms.json` changes every `unique` figure even though the underlying
data did not.
"""
import argparse
import json
import sys

import hfapi


class EmptyArm(Exception):
    """An arm matched nothing. Almost always a typo, never worth continuing past."""


class TooBroad(Exception):
    """The approved arms are larger than a run should walk. Phase 2's escape."""


class SweepFailed(Exception):
    """A walk died partway. Carries what was already gathered so it is not lost.

    One rate-limit response, one 5xx, or one arm that turns out to be
    unwalkable used to discard every page already fetched, because nothing is
    written until the last arm finishes. The pages are the expensive part of
    this skill, so the failure hands them back and the caller writes them out
    marked partial.
    """

    def __init__(self, tag, reason, records, manifest):
        super().__init__("arm %r failed partway: %s" % (tag, reason))
        self.tag = tag
        self.reason = reason
        self.records = records
        self.manifest = manifest


MAX_APPROVED = 20000     # plan, Phase 2: over this, go back to the owner


def arm_class(tag):
    return "arxiv" if tag.startswith("arxiv:") else "tag"


def check_size(tags, live):
    """Refuse an approved set too large to walk, before spending a request.

    `live` is the measured count per arm from the approval sheet
    (`mine.py sheet --live-out`). Estimates are not accepted: the sheet's
    numbers are the only counts this skill ever produces, and the API offers no
    total on a page.
    """
    refused = sorted(t for t in tags if t in live and live[t] is None)
    if refused:
        raise TooBroad(
            "the approval sheet could not walk %s, so it holds more records than "
            "this run enumerates and its size is unknown. Approving it anyway "
            "asks for a walk the sheet already refused. Drop it: %s"
            % ("these arms" if len(refused) > 1 else "this arm", ", ".join(refused)))
    known = {t: live[t] for t in tags
             if isinstance(live.get(t), int) and not isinstance(live.get(t), bool)}
    unmeasured = sorted(set(tags) - set(known))
    total = sum(known.values())
    if total <= MAX_APPROVED:
        return total, unmeasured
    ranked = sorted(known.items(), key=lambda kv: (-kv[1], kv[0]))
    raise TooBroad(
        "the approved arms hold %d live records, over the %d ceiling this run "
        "walks. Go back to the owner and drop arms before enumerating. Largest "
        "first: %s" % (total, MAX_APPROVED,
                       ", ".join("%s=%d" % (t, n) for t, n in ranked)))


def sweep(tags, fetch=None, live=None):
    """Walk every arm. Returns (records by id, manifest).

    Raises TooBroad before any request when `live` says the approved arms are
    over the ceiling, and SweepFailed (carrying the partial result) when a walk
    dies partway or the rows actually gathered pass the ceiling anyway.
    """
    tags = list(tags)
    if not tags:
        raise EmptyArm(
            "no arms to walk. An empty arms.json produces a fully rendered "
            "report of nothing, which reads as 'the topic is empty' rather "
            "than as a missing input. arms.json is a JSON list of tag strings.")
    unmeasured = sorted(tags)
    if live:
        _size, unmeasured = check_size(tags, live)
    records = {}
    arms = []
    gross = 0
    classes = {"tag": 0, "arxiv": 0}
    for tag in tags:
        try:
            rows = hfapi.walk(hfapi.models_url(filters=[tag]), fetch=fetch)
        except Exception as exc:
            raise SweepFailed(tag, "%s: %s" % (type(exc).__name__, exc), records,
                              _manifest(arms, gross, classes, records, unmeasured,
                                        partial=(tag, "%s: %s"
                                                 % (type(exc).__name__, exc))))
        if not rows:
            raise EmptyArm(
                "arm %r matched nothing. An unknown tag returns HTTP 200 with an "
                "empty array, so this is a typo far more often than it is a real "
                "absence. Check the case and separator variants." % tag)
        before = set(records)
        watermark = ""
        for row in rows:
            rid = row["id"]
            kept = records.setdefault(rid, dict(row, _arms=[]))
            if tag not in kept["_arms"]:
                kept["_arms"].append(tag)
            created = row.get("createdAt") or ""
            if created > watermark:
                watermark = created
        gross += len(rows)
        classes[arm_class(tag)] += 1
        arms.append({"tag": tag, "class": arm_class(tag), "total": len(rows),
                     "unique": len(set(records) - before), "watermark": watermark})
        if gross > MAX_APPROVED:
            reason = ("the arms walked so far already hold %d records, over the "
                      "%d ceiling. Go back to the owner and drop arms." % (gross,
                                                                          MAX_APPROVED))
            raise SweepFailed(tag, reason, records,
                              _manifest(arms, gross, classes, records, unmeasured,
                                        partial=(tag, reason)))
    return records, _manifest(arms, gross, classes, records, unmeasured)


def _manifest(arms, gross, classes, records, unmeasured, partial=None):
    """The manifest. `partial` marks a run that stopped short and names the arm.

    `unmeasured` names the approved arms the approval sheet never counted, so a
    reader can see that the pre-walk size check bounded only the measured part
    rather than the whole approved set.

    A partial manifest's arm list covers only the arms that finished, so every
    count in it is a floor rather than a total. Nothing downstream may read it
    as a completed sweep, which is why cmd_sweep exits non-zero when it writes
    one.
    """
    manifest = {
        "arms": arms,
        "unmeasured": unmeasured,
        "gross": gross,
        "union": len(records),
        "classes": classes,
        "single_instrument": classes["tag"] == 0 or classes["arxiv"] == 0,
    }
    if partial:
        tag, reason = partial
        manifest["partial"] = True
        manifest["failed_arm"] = tag
        manifest["failure"] = reason
    return manifest


def lineage(records):
    """Read expand[]=baseModels. No transitive fetching, no case normalisation.

    The list endpoint already returns, per model, a typed relation and the
    parents' canonical ids. That removes the 379 per-model fetches the manual
    walk needed, and the canonical ids remove the Qwen/ vs qwen/ split at the
    source rather than papering over it with a lowercase rule (which would also
    merge genuinely distinct owners).

    Resolution is 78.5% here against 81.2% for the raw cardData string. The
    difference is references to parents that no longer exist as public repos;
    those are marked unresolved rather than kept as a dangling family name.
    Every parent is kept: 8.6% of models declare more than one.
    """
    out = {}
    for row in records:
        base = row.get("baseModels")
        if not isinstance(base, dict):
            base = {}
        parents = [m.get("id") for m in (base.get("models") or []) if m.get("id")]
        out[row["id"]] = {
            "relation": base.get("relation") if parents else None,
            "parents": parents,
            "resolved": bool(parents),
        }
    return out


def lineage_summary(resolved):
    relations = {}
    roots = set()
    multi = 0
    ok = 0
    for entry in resolved.values():
        if not entry["resolved"]:
            continue
        ok += 1
        relations[entry["relation"]] = relations.get(entry["relation"], 0) + 1
        roots.update(entry["parents"])
        if len(set(entry["parents"])) > 1:
            multi += 1
    return {"resolved": ok, "unresolved": len(resolved) - ok,
            "relations": relations, "multi_parent": multi, "roots": len(roots)}


def cmd_lineage(args):
    records = json.load(open(args.records, encoding="utf-8"))
    resolved = lineage(records)
    summary = lineage_summary(resolved)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(resolved, fh, ensure_ascii=False)
    print("resolved   : %d / %d" % (summary["resolved"], len(resolved)))
    print("unresolved : %d (parent no longer public)" % summary["unresolved"])
    print("relations  : %s" % summary["relations"])
    print("roots      : %d   multi-parent: %d" % (summary["roots"], summary["multi_parent"]))
    if summary["resolved"] < len(resolved) * 0.5:
        print("\nWARNING: under half the population resolves. Family folding will "
              "not be informative here; bake.py should fall back to a flat list.")
    return 0


def _write_sweep(args, records, manifest):
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(list(records.values()), fh, ensure_ascii=False)
    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)


def cmd_sweep(args):
    tags = json.load(open(args.arms, encoding="utf-8"))
    live_path = getattr(args, "live", None)
    live = json.load(open(live_path, encoding="utf-8")) if live_path else None
    try:
        records, manifest = sweep(tags, live=live)
    except TooBroad as exc:
        print("REFUSED before walking: %s" % exc, file=sys.stderr)
        return 2
    except SweepFailed as exc:
        _write_sweep(args, exc.records, exc.manifest)
        print("PARTIAL sweep: %s" % exc, file=sys.stderr)
        print("%d records from %d completed arms written to %s; %s marks the "
              "manifest partial. Do not bake this: rerun the sweep."
              % (len(exc.records), len(exc.manifest["arms"]), args.out,
                 args.manifest), file=sys.stderr)
        return 1
    _write_sweep(args, records, manifest)
    for arm in manifest["arms"]:
        print("%-28s %-6s total=%-6d unique=%-6d watermark=%s"
              % (arm["tag"], arm["class"], arm["total"], arm["unique"],
                 arm["watermark"][:10]))
    print("gross=%d union=%d" % (manifest["gross"], manifest["union"]))
    if manifest["single_instrument"]:
        print("\nWARNING: single_instrument. This run used only one arm class, so "
              "its coverage rests on one relevance-ranked sample. Add "
              "filter=arxiv:<paper-id> arms before treating the union as the topic.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(required=True)
    s = sub.add_parser("sweep", help="walk approved arms to exhaustion")
    s.add_argument("--arms", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--manifest", required=True)
    s.add_argument("--live", default=None,
                   help="{tag: live count} from mine.py sheet --live-out; refuses "
                        "to walk when the approved arms exceed %d" % MAX_APPROVED)
    s.set_defaults(func=cmd_sweep)
    l = sub.add_parser("lineage", help="resolve upstream families from baseModels")
    l.add_argument("records")
    l.add_argument("--out", required=True)
    l.set_defaults(func=cmd_lineage)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
