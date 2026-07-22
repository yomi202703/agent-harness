#!/usr/bin/env python3
"""Measure one triage prompt against another on a vault that was already judged.

The criterion was grilled, the predicates were measured, the chain shape was
measured, and batch drift has a canary. The PROMPT that turns the criterion into
a verdict is the one lever never varied, and every verdict in every vault came
through it. This is the harness for varying it.

    ab.py sample VAULT --out DIR [--core N] [--out-n N]
    ab.py prompt VAULT --variant {current,minimal} --out FILE
    ab.py compare REFERENCE.json VARIANT.json [--label NAME]

Two things make the measurement readable, and both are easy to skip.

The FLOOR comes first. A variant disagreeing with the stored verdicts on 9% of
records means nothing until the same prompt's disagreement with itself is known,
and that number does not exist yet: `split --canary` measures it, but the two
live runs carried 5 canaries each (1/5 and 0/5 split), and 5 samples put the rate
somewhere across most of [0, 0.5]. So the first run of any A/B re-runs the
CURRENT prompt on the sample and compares against what is stored. Everything
after is read against that.

DIRECTION comes second. `in` -> `out` and `out` -> `in` are not the same event at
the same rate: the skill's whole asymmetry is that a wrong `in` costs one line of
reading and a wrong `out` is invisible loss. `compare` never reports a bare
disagreement rate without splitting it.

Separate from triage.py on purpose. That file is the production filter; variant
prompts are experiment artifacts, and a variant that leaks into a real run
produces verdicts nobody can attribute to a prompt afterwards. The toolbox
commands that DO live in triage.py (`terms`, `yield`, `--canary`) all read a
finished run; this one manufactures inputs, which is a different hazard.

The comparison is over `verdict` only, never `flag`. The stored verdicts of the
first vaults predate aspects and carry no flag at all, so a flag comparison there
would report every record as changed and measure nothing.
"""
import argparse, hashlib, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from triage import PROMPT, VERDICTS, _aspects, _criterion  # noqa: E402

# The whole template stripped to the two things a filter cannot work without:
# what to decide against, and what shape to answer in. If this scores like the
# full prompt, the ~2900 characters between them are decoration and the length
# question answers itself. If it scores worse, the per-block ablations are worth
# running and this says by how much they have to pay.
#
# Deliberately NOT stripped: the instruction to cover every id. Losing records
# silently is not a prompt variable under test, it is the failure the whole line
# exists to prevent, and a variant that drops half the batch would be scored as
# disagreement rather than as the broken run it is.
MINIMAL = """\
Decide, for each record below, whether it is in scope for the criterion.

## The criterion

{criterion}

## What to return

A JSON list, one object per input record, every id exactly once including the
ones you drop:

    [{{"id": "2607.14647", "verdict": "in", "why": "cross-request draft pruning with a runtime cost table"}}]

`verdict` is exactly `in` or `out`. `why` is one sentence.
"""

# One template block removed per variant, everything else byte-identical. The
# all-or-nothing MINIMAL cut three decision rules at once and could not say which
# of them mattered; these can, now that a floor exists to read them against.
#
# Blocks are named by their exact opening line rather than by index or regex: a
# block that stops matching is a template edit, and it must fail the build rather
# than quietly ablate nothing. Paragraph granularity, because that is the unit
# the template is actually written in.
ABLATE = {
    "role": "You are filtering arxiv abstracts",
    "abstract-only": "Read the abstract. Decide from the abstract alone",
    "no-repair": "Apply the criterion as written, including the parts that exclude.",
    "tiebreak-in": "When genuinely torn between in and out",
    "why-rules": "`verdict` is exactly `in` or `out`. `why` is one sentence",
    "unsettled": "Then, separately, the unsettled cases:",
}


def ablate(prompt, block):
    """PROMPT with one named paragraph removed, verbatim otherwise."""
    head = ABLATE[block]
    paras = prompt.split("\n\n")
    keep = [p for p in paras if not p.startswith(head)]
    if len(keep) == len(paras):
        raise SystemExit("ablation %r matched nothing: the template moved, and a "
                         "variant that silently removes nothing is worse than a "
                         "failed build" % block)
    return "\n\n".join(keep)


VARIANTS = dict({"current": PROMPT, "minimal": MINIMAL},
                **{"no-" + k: ablate(PROMPT, k) for k in ABLATE})


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _rows(doc, key):
    return doc[key] if isinstance(doc, dict) else doc


def _slim(r):
    """The record fields an executor sees. Same three `triage.py split` ships.

    Copied rather than imported: `split` defines it inside its own command, and
    the alternative -- reaching into that function or refactoring the production
    filter to expose it -- is a change to the line under test for the benefit of
    the harness testing it. If they ever diverge the A/B is measuring a different
    input than the run, so the shapes are asserted equal in the tests.
    """
    return {"id": r["id"], "title": r.get("title"), "abstract": r.get("abstract"),
            "comment": r.get("comment")}


def _spread(rows, k):
    """k rows spaced evenly across a sorted list, first and last included.

    The first k of an id-sorted set is one week of one month, and the prompt
    under test is being asked about the whole corpus. Deterministic because a
    sample nobody can reproduce cannot be re-run against a third variant.

    The integer-step version of this, which `split --canary` still uses to place
    canaries, does not span the list: `step = len // k` over-generates whenever
    `len % k`, and the `[:k]` that trims it discards from the END. Measured on
    the live vault, k=20 of 78 core records reached index 58 and the last 19 were
    structurally unreachable; k=20 of 257 `out` records stopped at 234. In dates
    that cut the last six days of the declared window out of every sample that
    could ever be drawn. Positions are computed in floating point and rounded
    instead, so index 0 and index len-1 are both reachable.
    """
    if k <= 0:
        return []
    if k >= len(rows):
        return list(rows)
    if k == 1:
        return [rows[len(rows) // 2]]
    return [rows[round(i * (len(rows) - 1) / (k - 1))] for i in range(k)]


def cmd_sample(a):
    """Stratified, because disagreement lives at the boundary.

    A uniform sample of this vault is 71% `out`, most of it papers no prompt
    would ever keep, and it would measure agreement on the easy cases. The
    boundary class is taken WHOLE: it is the set the criterion itself declared
    undecided, so it is where two prompts have room to differ, and at 26 records
    it is small enough to take entire.
    """
    recs = {r["id"]: r for r in _rows(_load(os.path.join(a.vault, "recs.json")), "records")}
    verdicts = _rows(_load(os.path.join(a.vault, "verdicts.json")), "verdicts")
    seen, first = set(), []
    for v in verdicts:  # a canary id carries one verdict per batch; first rules
        if v["id"] not in seen:
            seen.add(v["id"])
            first.append(v)
    boundary = sorted((v for v in first if v["verdict"] == "in"
                       and v.get("why", "").startswith("boundary:")), key=lambda v: v["id"])
    core = sorted((v for v in first if v["verdict"] == "in"
                   and not v.get("why", "").startswith("boundary:")), key=lambda v: v["id"])
    outs = sorted((v for v in first if v["verdict"] == "out"), key=lambda v: v["id"])
    strata = {"boundary": list(boundary), "core": _spread(core, a.core),
              "out": _spread(outs, a.out_n)}
    # Dropped BEFORE the counts are computed, not after. Reporting the intended
    # per-stratum numbers while the files hold the landed ones is how a stratum
    # silently shrinks: a synthetic vault with three ids in verdicts.json and not
    # in recs.json printed {"n": 5, "boundary": 3, ...} over a file holding two,
    # and the "boundary taken whole" invariant was gone with no message.
    dropped = {}
    for name, rows in strata.items():
        keep = [v for v in rows if v["id"] in recs]
        if len(keep) != len(rows):
            dropped[name] = [v["id"] for v in rows if v["id"] not in recs]
        strata[name] = keep
    picked = strata["boundary"] + strata["core"] + strata["out"]
    # Interleaved, deterministically, because the order the executor reads is an
    # input. Written stratum by stratum the live sample came out
    # BBBB...IIII...OOOO -- 46 `in` records and then 20 `out` records, contiguous
    # -- which hands a model reading in order the answer as position, and pushes
    # every arm toward agreement. Sorting by id would reintroduce the same thing
    # through the date the id encodes, so the shuffle is by a hash of the id:
    # stable across runs and across variants, unrelated to the verdict.
    order = {v["id"]: hashlib.sha256(v["id"].encode()).hexdigest() for v in picked}
    picked.sort(key=lambda v: order[v["id"]])
    os.makedirs(a.out, exist_ok=True)
    sample = os.path.join(a.out, "sample.json")
    ref = os.path.join(a.out, "reference.json")
    with open(sample, "w", encoding="utf-8") as fh:
        json.dump([_slim(recs[v["id"]]) for v in picked], fh, ensure_ascii=False, indent=1)
    with open(ref, "w", encoding="utf-8") as fh:
        json.dump(picked, fh, ensure_ascii=False, indent=1)
    # Population weights ride with the sample. Without them the aggregate rate is
    # unreadable and was in fact misread: `out` is 71% of this vault and was
    # sampled at 7.8%, `boundary` is 7% and was sampled whole, so the unweighted
    # mixture is a rate for no population that exists.
    pop = {"boundary": len(boundary), "core": len(core), "out": len(outs)}
    weights = os.path.join(a.out, "weights.json")
    with open(weights, "w", encoding="utf-8") as fh:
        json.dump({"population": pop,
                   "sampled": {k: len(v) for k, v in strata.items()},
                   "strata": {v["id"]: name for name, rows in strata.items() for v in rows}},
                  fh, ensure_ascii=False, indent=1)
    out = {"sample": sample, "reference": ref, "weights": weights, "n": len(picked),
           "population": pop, "sampled": {k: len(v) for k, v in strata.items()}}
    if dropped:
        out["dropped_not_in_recs"] = dropped
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_prompt(a):
    """Build a variant prompt from the vault's own STATUS, never by hand.

    Both arms have to read the same criterion, or the experiment measures the
    criterion instead of the prompt.
    """
    status = os.path.join(a.vault, "STATUS.md")
    criterion = _criterion(status)
    body = VARIANTS[a.variant]
    # Parsed for every variant, used by the ones that interpolate it. Guarded by
    # `if "{aspects}" in body` the strict read fired for `current` alone, so a
    # STATUS with an unreadable aspect line failed one arm and silently built the
    # other -- the two arms would not have been validating the same vault.
    aspects = _aspects(status, strict=True)
    if "{aspects}" in body:
        filled = body.format(
            criterion=criterion,
            aspects="\n".join("- %s: %s" % (slug, d) for slug, d in aspects) or
            "(none declared in this vault: every `in` takes the flag `other`)")
    else:
        filled = body.format(criterion=criterion)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(filled)
    print(json.dumps({"variant": a.variant, "out": a.out, "chars": len(filled),
                      "criterion_chars": len(criterion)}, ensure_ascii=False))
    return 0


def _index(rows, what):
    """id -> verdict, refusing the shapes that would otherwise score as agreement.

    The first version subtracted the two flip lists from the shared count, so
    anything that was neither the exact string `in` nor `out` fell through to
    `agree`. A variant returning "IN", "in ", null, or no `verdict` key at all
    scored a flawless run: measured 4 records, 4 agree, rate 0.0. Case and
    surrounding space are normalised because they are transcription noise; a
    value that is still not a verdict after that is an error about the file, and
    a duplicated id is refused rather than resolved last-wins, which is what a
    dict comprehension silently did while `cmd_sample` documented first-wins for
    the same situation two functions away.
    """
    out, bad, dupes = {}, [], []
    for r in rows:
        i = r.get("id")
        v = (r.get("verdict") or "").strip().lower()
        if i in out:
            dupes.append(i)
            continue
        if v not in VERDICTS:
            bad.append({"id": i, "verdict": r.get("verdict")})
            continue
        out[i] = v
    if bad or dupes:
        raise SystemExit(json.dumps(
            {"error": "%s is not scorable" % what, "unreadable_verdicts": bad,
             "duplicate_ids": sorted(set(dupes))}, ensure_ascii=False, indent=1))
    return out


def compare(reference, variant, strata=None, population=None):
    """Directional disagreement between two verdict sets over the shared ids.

    Per stratum whenever the sample declared strata, because the aggregate is
    what hid the result last time: over a sample holding the boundary class whole
    and 7.8% of the `out` class, an arm making twice as many `out` errors read as
    parity. `weighted_rate` reweights the per-stratum rates by the population the
    sample was drawn from, and is the only number here that describes the corpus.

    Coverage is reported rather than assumed: a variant that answered 40 of 66
    records is not a 0% disagreement, and reading it as one is how a broken run
    scores best.
    """
    ref = _index(reference, "reference")
    var = _index(variant, "variant")
    shared = sorted(set(ref) & set(var))
    in_to_out = [i for i in shared if ref[i] == "in" and var[i] == "out"]
    out_to_in = [i for i in shared if ref[i] == "out" and var[i] == "in"]
    dis = set(in_to_out) | set(out_to_in)
    res = {
        "reference_n": len(ref),
        "variant_n": len(var),
        "compared": len(shared),
        "missing_from_variant": sorted(set(ref) - set(var)),
        "not_in_reference": sorted(set(var) - set(ref)),
        "agree": len(shared) - len(dis),
        "disagree": len(dis),
        "rate": round(len(dis) / len(shared), 4) if shared else None,
        # Split always. A wrong `in` costs one line of reading; a wrong `out` is
        # invisible loss, so the same rate means different things by direction.
        "in_to_out": in_to_out,
        "out_to_in": out_to_in,
    }
    if strata:
        rows, weighted, total = {}, 0.0, sum((population or {}).values())
        for name in sorted(set(strata.values())):
            ids = [i for i in shared if strata.get(i) == name]
            d = [i for i in ids if i in dis]
            rate = len(d) / len(ids) if ids else None
            rows[name] = {"n": len(ids), "disagree": len(d),
                          "rate": round(rate, 4) if rate is not None else None,
                          "ids": d}
            if rate is not None and total and population.get(name):
                weighted += rate * population[name] / total
        res["by_stratum"] = rows
        if total:
            res["population"] = population
            res["weighted_rate"] = round(weighted, 4)
    return res


def cmd_compare(a):
    strata = population = None
    if a.weights:
        w = _load(a.weights)
        strata, population = w.get("strata"), w.get("population")
    out = compare(_rows(_load(a.reference), "verdicts"),
                  _rows(_load(a.variant), "verdicts"), strata, population)
    if a.label:
        out = {"label": a.label, **out}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="stratified sample of an already-judged vault")
    s.add_argument("vault")
    s.add_argument("--out", required=True, help="directory for sample.json and reference.json")
    s.add_argument("--core", type=int, default=20, help="core `in` records to take")
    s.add_argument("--out-n", type=int, default=20, dest="out_n", help="`out` records to take")
    s.set_defaults(func=cmd_sample)
    p = sub.add_parser("prompt", help="build one variant prompt from the vault STATUS")
    p.add_argument("vault")
    p.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_prompt)
    c = sub.add_parser("compare", help="directional disagreement between two verdict sets")
    c.add_argument("reference")
    c.add_argument("variant")
    c.add_argument("--weights", help="weights.json from `sample`; enables the "
                                     "per-stratum and population-weighted rates")
    c.add_argument("--label")
    c.set_defaults(func=cmd_compare)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
