#!/usr/bin/env python3
"""Abstract triage: batch an enumerated set out, check the verdicts back in.

Enumeration returns an UNORDERED set -- date windows carry no relevance signal
at all -- so a triage layer is required, not an optimization. It is also where
the whole sweep can quietly fail: an agent handed 600 abstracts can drop 40 of
them and return a confident-looking list, and nothing downstream would notice.
Losslessness was proved for the fetch (leaves sum to parent); this restores the
same property for the read.

    split  records.json --batch N --out DIR   write batches for the triage agents
    check  records.json verdicts.json         every input id has exactly one verdict

The verdict contract is deliberately thin: one line per paper, url + in/out + one
sentence of why. A paper dropped WITHOUT a sentence is the failure mode this
exists to prevent -- the run's whole claim is that every reduction stage is
explicit and reversible, and an unexplained drop breaks that at the widest stage.

Verdict file shape (JSON list):
    [{"id": "2409.04003", "verdict": "in", "why": "measures decode latency ..."}]
`verdict` is `in` or `out`. Anything else is a rejected file, not a warning.
"""
import argparse, json, os, sys

VERDICTS = ("in", "out")
WHY_MIN = 12  # a "why" shorter than this is not a reason, it is a shrug


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def cmd_split(a):
    recs = _load(a.records)
    os.makedirs(a.out, exist_ok=True)
    n = 0
    for i in range(0, len(recs), a.batch):
        chunk = [{"id": r["id"], "title": r.get("title"),
                  "abstract": r.get("abstract"),
                  # comments carry venue acceptance by convention, which can move an
                  # in/out call. Shipped here so the A/B on triage INPUT (abstract
                  # only vs +comment) is a flag on the prompt, not a re-fetch.
                  "comment": r.get("comment")} for r in recs[i:i + a.batch]]
        p = os.path.join(a.out, "batch-%02d.json" % (i // a.batch))
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(chunk, fh, ensure_ascii=False, indent=1)
        n += 1
    print(json.dumps({"records": len(recs), "batches": n, "batch_size": a.batch,
                      "out": os.path.abspath(a.out)}, ensure_ascii=False))
    return 0


def cmd_check(a):
    recs = _load(a.records)
    want = {r["id"] for r in recs}
    verdicts = _load(a.verdicts)
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    seen, dupes, bad_verdict, no_why = {}, [], [], []
    for v in verdicts:
        i = v.get("id")
        if i in seen:
            dupes.append(i)
            continue
        seen[i] = v
        if v.get("verdict") not in VERDICTS:
            bad_verdict.append({"id": i, "verdict": v.get("verdict")})
        if len((v.get("why") or "").strip()) < WHY_MIN:
            no_why.append(i)
    missing = sorted(want - set(seen))
    extra = sorted(set(seen) - want)  # an id nobody enumerated = hallucinated
    kept = [i for i, v in seen.items() if v.get("verdict") == "in"]
    report = {
        "records": len(want),
        "verdicts": len(seen),
        "missing": missing[:50],
        "missing_total": len(missing),
        "extra": extra[:50],
        "extra_total": len(extra),
        "duplicate_ids": sorted(set(dupes))[:50],
        "bad_verdict": bad_verdict[:50],
        "no_why": no_why[:50],
        "no_why_total": len(no_why),
        "in_scope": len(kept),
        "out_of_scope": len(seen) - len(kept),
    }
    report["ok"] = not (missing or extra or dupes or bad_verdict or no_why)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split", help="batch an enumerated record set for triage agents")
    s.add_argument("records")
    s.add_argument("--batch", type=int, default=200)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_split)
    c = sub.add_parser("check", help="verify triage covered every enumerated record")
    c.add_argument("records")
    c.add_argument("verdicts")
    c.set_defaults(func=cmd_check)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
