#!/usr/bin/env python3
"""Walk each approved arm to exhaustion and record exactly what that proves.

    enumerate.py sweep --arms arms.json --out recs.json --manifest manifest.json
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
wrong; the neighbourhood probe in mine.py is the real defence.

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


def arm_class(tag):
    return "arxiv" if tag.startswith("arxiv:") else "tag"


def sweep(tags, fetch=None):
    """Walk every arm. Returns (records by id, manifest)."""
    records = {}
    arms = []
    gross = 0
    classes = {"tag": 0, "arxiv": 0}
    for tag in tags:
        rows = hfapi.walk(hfapi.models_url(filters=[tag]), fetch=fetch)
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
    manifest = {
        "arms": arms,
        "gross": gross,
        "union": len(records),
        "classes": classes,
        "single_instrument": classes["tag"] == 0 or classes["arxiv"] == 0,
    }
    return records, manifest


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


def cmd_sweep(args):
    tags = json.load(open(args.arms, encoding="utf-8"))
    records, manifest = sweep(tags)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(list(records.values()), fh, ensure_ascii=False)
    with open(args.manifest, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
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
    s.set_defaults(func=cmd_sweep)
    l = sub.add_parser("lineage", help="resolve upstream families from baseModels")
    l.add_argument("records")
    l.add_argument("--out", required=True)
    l.set_defaults(func=cmd_lineage)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
