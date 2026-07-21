#!/usr/bin/env python3
"""Abstract triage: batch an enumerated set out, check the verdicts back in.

Enumeration returns an UNORDERED set -- date windows carry no relevance signal
at all -- so a triage layer is required, not an optimization. It is also where
the whole sweep can quietly fail: an agent handed 600 abstracts can drop 40 of
them and return a confident-looking list, and nothing downstream would notice.
Losslessness was proved for the fetch (leaves sum to parent); this restores the
same property for the read.

    prompt STATUS.md --out FILE               build the triage prompt from the criterion
    split  records.json --batch N --out DIR --canary K   write batches; K shared canaries
    check  records.json verdicts.json --canaries FILE    every input id has exactly one verdict
    yield  records.json verdicts.json         per-predicate in-scope yield
    terms  records.json verdicts.json predicates.json    in-set vocabulary no predicate carries

The verdict contract is deliberately thin: one line per paper, url + in/out + one
sentence of why. A paper dropped WITHOUT a sentence is the failure mode this
exists to prevent -- the run's whole claim is that every reduction stage is
explicit and reversible, and an unexplained drop breaks that at the widest stage.

Verdict file shape (JSON list):
    [{"id": "2409.04003", "verdict": "in", "why": "measures decode latency ..."}]
`verdict` is `in` or `out`. Anything else is a rejected file, not a warning.
"""
import argparse, hashlib, json, os, re, sys

VERDICTS = ("in", "out")
WHY_MIN = 12  # a "why" shorter than this is not a reason, it is a shrug

PROMPT = """\
You are filtering arxiv abstracts against one criterion. You are not summarizing
anything and nobody downstream reads the papers on your say-so; the owner reads
them. Your one job is to decide, for each record, whether it is in scope.

## The criterion

{criterion}

## How to decide

Read the abstract. Decide from the abstract alone -- it is enough, and no full
text is available to you.

Apply the criterion as written, including the parts that exclude. Do not repair
it, extend it to a case it does not mention, or invent a distinction it does not
draw. A case the criterion does not settle is reported as unsettled, not decided
by your own line: the unsettled list is the most valuable thing you return after
the verdicts themselves, because it is what sharpens the criterion next time.

When genuinely torn between in and out on a case the criterion does cover, choose
in. A wrong `in` costs the owner one abstract. A wrong `out` is invisible loss,
and the whole point of enumerating exhaustively was to not lose things invisibly.

## What to return

A JSON list, one object per input record, every id exactly once including the
ones you drop:

    [{{"id": "2607.14647", "verdict": "in", "why": "cross-request draft pruning with a runtime cost table"}}]

`verdict` is exactly `in` or `out`. `why` is one sentence: for an `in`, name the
mechanism; for an `out`, name what the paper is about instead. Never "not
relevant" -- the `why` on an `out` is the only record of what was discarded, and
it is what makes this a filter rather than a black box that returned a shorter
list.

Then, separately, the unsettled cases: the id, the call you made, and one clause
naming the gap in the CRITERION rather than the difficulty of the paper. "The
criterion does not say whether training-time compute counts" is reusable; "this
paper was hard to judge" is not.
"""


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _criterion(path):
    """Pull the `## criterion` section out of a vault STATUS.md, verbatim.

    Verbatim because the criterion is the run's contract. A prompt that
    paraphrases it is a second criterion nobody approved, and the drift is
    invisible: every stage downstream still reports faithfully against whatever
    it was actually given.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"^##\s+criterion\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m or not m.group(1).strip():
        raise SystemExit(
            "%s has no `## criterion` section.\n"
            "  The criterion is settled with the owner by grill and written into the\n"
            "  vault STATUS verbatim. Without it there is nothing to filter against,\n"
            "  and a run that derives one from the original request writes one broader\n"
            "  than what was asked." % path)
    return m.group(1).strip()


def _criterion_hash(criterion):
    return hashlib.sha256(criterion.encode("utf-8")).hexdigest()[:12]


def _shown_path(status_path):
    return status_path + ".shown"


def cmd_prompt(a):
    """Generate the triage prompt from the criterion, and record what it was built from.

    Generated rather than written, because a hand-written prompt is where a run
    drifts back to reasoning from the owner's original sentence. Four passes over
    one record set returned 19 / 17 / 12 / 17 in-scope that way.
    """
    criterion = _criterion(a.status)
    body = PROMPT.format(criterion=criterion)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(body)
    else:
        sys.stdout.write(body)
    with open(_shown_path(a.status), "w", encoding="utf-8") as fh:
        fh.write(_criterion_hash(criterion) + "\n")
    sys.stderr.write(json.dumps({"criterion_chars": len(criterion),
                                 "out": os.path.abspath(a.out) if a.out else None},
                                ensure_ascii=False) + "\n")
    return 0


def cmd_split(a):
    """Batch the records out, bound to the criterion whose prompt was displayed.

    The check is on `split` because this is the last step before an executor is
    dispatched, and dispatch is where the spending happens. It keys on the
    criterion rather than on the run, so one showing covers every re-run against
    that criterion; editing the criterion is what invalidates it.

    This binds the batch to the prompt that was shown. It does not establish that
    the owner approved it: an earlier version asked the caller to pass back a hash
    the caller had computed itself, which checked nothing and made the agent the
    only path to a value the owner was meant to verify. Approval is the skill's
    stop-and-wait, which holds because an agent cannot author the owner's turn.

    --canary K plants the same K records in every batch, unmarked. Batches share
    no context, and the unsettled list is self-report: a batch that confidently
    decides a case the criterion does not settle reports nothing (the v3 failure
    was exactly a run inventing a line rather than flagging it). Two batches
    deciding one record differently is that failure made visible. Agreement on K
    records proves nothing about the rest; disagreement is the detectable
    direction, and it is the only direction this instrument reads.
    """
    shown = _shown_path(a.criterion)
    have = open(shown, encoding="utf-8").read().strip() if os.path.exists(shown) else None
    if have != _criterion_hash(_criterion(a.criterion)):
        raise SystemExit(
            "refusing to batch: %s.\n"
            "  Run `triage.py prompt <STATUS.md>`, show the owner the prompt the\n"
            "  executors will actually receive, in full, and wait for them.\n"
            "  The criterion decides every verdict in the run and is the one thing no\n"
            "  downstream check can catch being wrong."
            % ("this criterion's prompt was never generated" if have is None
               else "the criterion changed after its prompt was generated"))
    recs = _load(a.records)
    os.makedirs(a.out, exist_ok=True)

    def _slim(r):
        return {"id": r["id"], "title": r.get("title"),
                "abstract": r.get("abstract"),
                # comments carry venue acceptance by convention, which can move an
                # in/out call. Shipped here so the A/B on triage INPUT (abstract
                # only vs +comment) is a flag on the prompt, not a re-fetch.
                "comment": r.get("comment")}

    canary_ids = []
    if a.canary and len(recs) > a.batch:  # a single batch has nothing to disagree with
        step = max(1, len(recs) // a.canary)
        canary_ids = [recs[i]["id"] for i in range(step // 2, len(recs), step)][:a.canary]
    canary_recs = [_slim(r) for r in recs if r["id"] in set(canary_ids)]

    n = 0
    for i in range(0, len(recs), a.batch):
        chunk = [_slim(r) for r in recs[i:i + a.batch]]
        have = {c["id"] for c in chunk}
        chunk += [c for c in canary_recs if c["id"] not in have]
        p = os.path.join(a.out, "batch-%02d.json" % (i // a.batch))
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(chunk, fh, ensure_ascii=False, indent=1)
        n += 1
    if canary_ids:
        with open(os.path.join(a.out, "canaries.json"), "w", encoding="utf-8") as fh:
            json.dump({"canaries": canary_ids, "batches": n}, fh, ensure_ascii=False, indent=1)
    print(json.dumps({"records": len(recs), "batches": n, "batch_size": a.batch,
                      "canaries": canary_ids,
                      "out": os.path.abspath(a.out)}, ensure_ascii=False))
    return 0


def cmd_yield(a):
    """Per-predicate in-scope yield, from the triage verdicts already produced.

    A predicate is not judged by how many records it returns. A hit count is
    predicate times window and says nothing about the subject, so a bigger set is
    not more coverage -- it is just a bigger set. The question a predicate has to
    answer is how many IN-SCOPE papers it brought, and how many of those nothing
    else would have found.

    `unique_in` is the column that decides whether a predicate earns its place:
    a predicate with high `in_scope` but zero `unique_in` is fully covered by its
    neighbours and costs abstracts to re-read papers already in hand. A predicate
    with low in-rate and non-zero `unique_in` is still doing work no other one does.

    Both fall out of data the run already has, because enumeration records `via`
    per record and triage records a verdict per id. Nothing is re-read.
    """
    recs = {r["id"]: r for r in _load(a.records)}
    verdicts = _load(a.verdicts)
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    first = {}  # canary re-reads duplicate ids; first verdict rules, same as check
    for v in verdicts:
        first.setdefault(v.get("id"), v.get("verdict"))
    kept = {i for i, verdict in first.items() if verdict == "in"}
    per = {}
    for r in recs.values():
        for p in (r.get("via") or ["(unknown)"]):
            s = per.setdefault(p, {"records": 0, "in_scope": 0, "unique_in": 0})
            s["records"] += 1
            if r["id"] in kept:
                s["in_scope"] += 1
                if len(r.get("via") or []) == 1:
                    s["unique_in"] += 1
    rows = []
    for p, s in per.items():
        rows.append({"predicate": p, **s,
                     "in_rate": round(s["in_scope"] / s["records"], 3) if s["records"] else 0.0})
    rows.sort(key=lambda r: (-r["unique_in"], -r["in_scope"]))
    print(json.dumps({"in_scope_total": len(kept & set(recs)),
                      "records": len(recs),
                      "predicates": rows}, ensure_ascii=False, indent=2))
    return 0


def cmd_check(a):
    """Coverage and integrity of the verdicts, plus the canary read-back.

    A canary id legitimately carries one verdict per batch, so those duplicates
    are not errors. What the read-back reports is the split: a canary whose
    verdicts disagree is a case the criterion did not settle, however confidently
    each batch decided it, and it belongs in unsettled.md. That routing is
    doctrine, not exit code: disagreement is a criterion finding, not a defect in
    the file, so `ok` stays a statement about mechanical integrity only.
    """
    recs = _load(a.records)
    want = {r["id"] for r in recs}
    canary = set()
    if a.canaries:
        canary = set(_load(a.canaries).get("canaries", []))
    verdicts = _load(a.verdicts)
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    by_id, dupes, bad_verdict, no_why = {}, [], [], []
    for v in verdicts:
        i = v.get("id")
        if v.get("verdict") not in VERDICTS:
            bad_verdict.append({"id": i, "verdict": v.get("verdict")})
        if len((v.get("why") or "").strip()) < WHY_MIN:
            no_why.append(i)
        if i in by_id:
            if i not in canary:
                dupes.append(i)
            by_id[i].append(v)
        else:
            by_id[i] = [v]
    missing = sorted(want - set(by_id))
    extra = sorted(set(by_id) - want)  # an id nobody enumerated = hallucinated
    disagreements = []
    for i in sorted(canary & set(by_id)):
        calls = [v.get("verdict") for v in by_id[i]]
        if len(set(calls)) > 1:
            disagreements.append({"id": i, "calls": {c: calls.count(c) for c in sorted(set(calls))}})
    kept = [i for i, vs in by_id.items() if vs[0].get("verdict") == "in"]
    no_why = sorted(set(no_why))
    report = {
        "records": len(want),
        "verdicts": len(by_id),
        "missing": missing[:50],
        "missing_total": len(missing),
        "extra": extra[:50],
        "extra_total": len(extra),
        "duplicate_ids": sorted(set(dupes))[:50],
        "bad_verdict": bad_verdict[:50],
        "no_why": no_why[:50],
        "no_why_total": len(no_why),
        "in_scope": len(kept),
        "out_of_scope": len(by_id) - len(kept),
        "canaries": sorted(canary),
        "canary_disagreements": disagreements,
    }
    report["ok"] = not (missing or extra or dupes or bad_verdict or no_why)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


# Function words plus universal paper boilerplate only. Domain-generic words
# (model, generation, language) are deliberately NOT here: the lift ranking
# demotes them by measurement, and a hand-tuned stoplist is a prior in disguise.
_STOP = frozenset("""
a an the and or of to in on for with without from by as at is are be been was
were will would could should this that these those it its we our their they them
than then there here which who whose what when where while how why not no nor
into onto over under between across within during against toward towards via per
such more most many much both each either any all some few first second two
three one can may might must do does did done have has had having only also just
however moreover furthermore therefore thus hence yet still even further well
i.e e.g ie eg et al etc
paper papers propose proposes proposed present presents presented introduce
introduces method methods approach approaches result results show shows shown
demonstrate demonstrates novel new existing recent prior state art achieve
achieves achieving improve improves improved improvement improvements
significantly outperform outperforms experiment experiments experimental
evaluate evaluated evaluation benchmark benchmarks task tasks performance based
using use used work works study studies
""".split())

_WORD = re.compile(r"[a-z][a-z0-9]{2,}")


def _terms_of(rec):
    """Unigrams and bigrams of a record's title+abstract, stopwords removed.

    Bigrams are adjacent pairs AFTER stopword removal on purpose: arxiv drops
    stopwords inside a quoted phrase before matching, so "chain thought" is the
    form a predicate would actually take. The output is candidate vocabulary for
    a human to review, not predicates to run unreviewed.
    """
    toks = [w for w in _WORD.findall(
        ((rec.get("title") or "") + " " + (rec.get("abstract") or ""))
        .lower().replace("-", " ")) if w not in _STOP]
    return set(toks) | {" ".join(p) for p in zip(toks, toks[1:])}


def _predicate_blob(preds):
    """Every string in the predicates file, flattened to one word-searchable blob.

    Deliberately takes ALL strings wherever they sit in the JSON, because the
    file's schema is trawl's, not ours; over-collecting marks at most a few extra
    terms as already-covered, which only mutes suggestions, never invents them.
    """
    strings = []

    def walk(x):
        if isinstance(x, str):
            strings.append(x)
        elif isinstance(x, list):
            for e in x:
                walk(e)
        elif isinstance(x, dict):
            for e in x.values():
                walk(e)

    walk(preds)
    blob = " ".join(strings).lower().replace("-", " ").replace('"', " ")
    blob = re.sub(r"\b(abs|ti|all|cat|au|co|jr|rn|id):", " ", blob)
    blob = re.sub(r"\b(and|or|andnot)\b", " ", blob)
    blob = re.sub(r"[()]", " ", blob)
    return " %s " % re.sub(r"\s+", " ", blob).strip()


def cmd_terms(a):
    """Mine the in set for content vocabulary no predicate carries.

    The predicate set is the one input the coverage proof cannot check: a
    lossless sweep of a net with a hole is exactly as lossless as one without.
    This is the cheapest no-GT probe for that hole. The in set's own abstracts
    name the field's vocabulary; a term frequent among `in` records, rare among
    `out`, and absent from every predicate is a candidate arm the net may be
    missing. Whether it IS a hole is decided downstream: enumerate the term over
    the same window through the normal review gate and triage only the delta. A
    delta record that triages `in` is a proven hole, named by the term that
    found it.

    Limit, stated because it is structural: the probe reaches only vocabulary
    adjacent to what was already found. A sub-community entirely absent from the
    in set is invisible to it. It can prove a hole; it can never prove the
    absence of one.
    """
    recs = _load(a.records)
    verdicts = _load(a.verdicts)
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    first = {}  # canary re-reads duplicate ids; first verdict rules, same as check
    for v in verdicts:
        first.setdefault(v.get("id"), v.get("verdict"))
    kept = {i for i, verdict in first.items() if verdict == "in"}
    blob = _predicate_blob(_load(a.predicates))
    in_df, out_df, n_in, n_out = {}, {}, 0, 0
    for r in recs:
        df = in_df if r["id"] in kept else out_df
        if r["id"] in kept:
            n_in += 1
        else:
            n_out += 1
        for t in _terms_of(r):
            df[t] = df.get(t, 0) + 1
    rows = []
    for t, c in in_df.items():
        if c < a.min_in or (" %s " % t) in blob:
            continue
        lift = (c / n_in) / ((out_df.get(t, 0) + 1) / (n_out + 1)) if n_in else 0.0
        rows.append({"term": t, "in_df": c, "out_df": out_df.get(t, 0),
                     "lift": round(lift, 2)})
    rows.sort(key=lambda r: (-r["lift"], -r["in_df"], r["term"]))
    print(json.dumps({"in_records": n_in, "out_records": n_out,
                      "note": "candidate arms, not predicates: review-gate any addition",
                      "terms": rows[:a.top]}, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt", help="build the triage prompt from the vault criterion")
    p.add_argument("status", help="the vault STATUS.md carrying the `## criterion` section")
    p.add_argument("--out", default="", help="write here instead of stdout")
    p.set_defaults(func=cmd_prompt)
    s = sub.add_parser("split", help="batch an enumerated record set for triage agents")
    s.add_argument("records")
    s.add_argument("--batch", type=int, default=200)
    s.add_argument("--out", required=True)
    s.add_argument("--criterion", required=True, help="the vault STATUS.md the prompt was built from")
    s.add_argument("--canary", type=int, default=0,
                   help="plant the same K records in every batch; disagreement across batches is a criterion finding")
    s.set_defaults(func=cmd_split)
    c = sub.add_parser("check", help="verify triage covered every enumerated record")
    c.add_argument("records")
    c.add_argument("verdicts")
    c.add_argument("--canaries", default="", help="canaries.json written by split; canary duplicates are expected, disagreements reported")
    c.set_defaults(func=cmd_check)
    y = sub.add_parser("yield", help="per-predicate in-scope yield and unique contribution")
    y.add_argument("records")
    y.add_argument("verdicts")
    y.set_defaults(func=cmd_yield)
    t = sub.add_parser("terms", help="in-set vocabulary that no predicate carries: candidate arms for the net")
    t.add_argument("records")
    t.add_argument("verdicts")
    t.add_argument("predicates", help="the predicates.json the sweep ran with")
    t.add_argument("--min-in", type=int, default=3, help="minimum in-set document frequency")
    t.add_argument("--top", type=int, default=40)
    t.set_defaults(func=cmd_terms)
    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
