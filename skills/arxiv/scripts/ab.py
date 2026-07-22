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
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from triage import PROMPT, _aspects, _criterion  # noqa: E402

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

VARIANTS = {"current": PROMPT, "minimal": MINIMAL}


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
    """k rows spaced evenly through a sorted list, not the first k.

    The first k of an id-sorted set is one week of one month, and the prompt
    under test is being asked about the whole corpus. Same idiom `split --canary`
    uses to place canaries, and deterministic for the same reason: a sample
    nobody can reproduce cannot be re-run against a third variant.
    """
    if k >= len(rows):
        return list(rows)
    step = max(1, len(rows) // k)
    return [rows[i] for i in range(step // 2, len(rows), step)][:k]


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
    picked = list(boundary) + _spread(core, a.core) + _spread(outs, a.out_n)
    picked = [v for v in picked if v["id"] in recs]
    os.makedirs(a.out, exist_ok=True)
    sample = os.path.join(a.out, "sample.json")
    ref = os.path.join(a.out, "reference.json")
    with open(sample, "w", encoding="utf-8") as fh:
        json.dump([_slim(recs[v["id"]]) for v in picked], fh, ensure_ascii=False, indent=1)
    with open(ref, "w", encoding="utf-8") as fh:
        json.dump(picked, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"sample": sample, "reference": ref, "n": len(picked),
                      "boundary": len(boundary),
                      "core": min(a.core, len(core)), "out": min(a.out_n, len(outs))},
                     ensure_ascii=False))
    return 0


def cmd_prompt(a):
    """Build a variant prompt from the vault's own STATUS, never by hand.

    Both arms have to read the same criterion, or the experiment measures the
    criterion instead of the prompt.
    """
    status = os.path.join(a.vault, "STATUS.md")
    criterion = _criterion(status)
    body = VARIANTS[a.variant]
    if "{aspects}" in body:
        aspects = _aspects(status, strict=True)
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


def compare(reference, variant):
    """Directional disagreement between two verdict sets over the shared ids.

    Coverage is reported rather than assumed: a variant that answered 40 of 66
    records is not a 0% disagreement, and reading it as one is how a broken run
    scores best.
    """
    ref = {v["id"]: v.get("verdict") for v in reference}
    var = {v["id"]: v.get("verdict") for v in variant}
    shared = sorted(set(ref) & set(var))
    in_to_out = [i for i in shared if ref[i] == "in" and var[i] == "out"]
    out_to_in = [i for i in shared if ref[i] == "out" and var[i] == "in"]
    return {
        "reference_n": len(ref),
        "variant_n": len(var),
        "compared": len(shared),
        "missing_from_variant": sorted(set(ref) - set(var)),
        "not_in_reference": sorted(set(var) - set(ref)),
        "agree": len(shared) - len(in_to_out) - len(out_to_in),
        "disagree": len(in_to_out) + len(out_to_in),
        "rate": round((len(in_to_out) + len(out_to_in)) / len(shared), 4) if shared else None,
        # Split always. A wrong `in` costs one line of reading; a wrong `out` is
        # invisible loss, so the same rate means different things by direction.
        "in_to_out": in_to_out,
        "out_to_in": out_to_in,
    }


def cmd_compare(a):
    out = compare(_rows(_load(a.reference), "verdicts"), _rows(_load(a.variant), "verdicts"))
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
    c.add_argument("--label")
    c.set_defaults(func=cmd_compare)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
