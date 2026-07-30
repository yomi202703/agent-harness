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
    check  records.json verdicts.json --canaries FILE --aspects STATUS.md   every input id has exactly one verdict
    yield  records.json verdicts.json         per-predicate in-scope yield
    terms  records.json verdicts.json predicates.json    in-set vocabulary no predicate carries

The verdict contract is deliberately thin: one line per paper, url + in/out + one
sentence of why. A paper dropped WITHOUT a sentence is the failure mode this
exists to prevent -- the run's whole claim is that every reduction stage is
explicit and reversible, and an unexplained drop breaks that at the widest stage.

Verdict file shape (JSON list):
    [{"id": "2409.04003", "verdict": "in", "flag": "memory-write", "why": "measures decode latency ..."}]
`verdict` is `in` or `out`. Anything else is a rejected file, not a warning.
`flag` files an `in` under one aspect declared in the vault STATUS; an `out`
carries none. It is checked only when `check --aspects` is passed, so vaults
frozen before aspects existed still verify.
"""
import argparse, hashlib, json, os, re, sys

VERDICTS = ("in", "out")
WHY_MIN = 12  # a "why" shorter than this is not a reason, it is a shrug

# The shrugs the length floor cannot catch. The prompt forbids "not relevant" by
# name, and "not relevant" is exactly 12 characters, so the one phrase the
# contract calls out was the one the check waved through. Raising WHY_MIN instead
# would be picking a number to exclude a string, which is how the collision
# happened; this names what it refuses. Matched against the WHOLE normalized
# `why`, never as a substring: "out of scope: a retrieval paper, not an agent"
# is a reason, and only a bare "out of scope" is a shrug. Latent rather than live
# when written -- the agent-experience vault's shortest `why` is 67 characters --
# so it closes the hole before it is used rather than after.
SHRUG = {"not relevant", "irrelevant", "not applicable", "out of scope",
         "off topic", "off-topic", "no", "n/a", "na", "none", "unrelated",
         "does not apply", "not related", "無関係", "関係なし", "対象外", "不明"}


def is_shrug(why):
    """True when the whole `why` is a refused phrase, punctuation and case aside.

    The stops are stripped so that a trailing period cannot walk a shrug past a
    set membership test.
    """
    return (why or "").strip().strip(".,;:!?。、 ").strip().lower() in SHRUG

PROMPT = """\
You are filtering arxiv abstracts against one criterion. You are not summarizing
anything and nobody downstream reads the papers on your say-so; the owner reads
them. Your one job is to decide, for each record, whether it is in scope.

## The criterion

{criterion}

## The aspects

Every record you keep is also filed under exactly one aspect, so the owner reads
the in set in blocks rather than as one undifferentiated list. The aspects are
fixed here; you do not invent, rename, or merge them.

{aspects}

Use `other` for an `in` that no aspect above fits. `other` is a legitimate call,
not a failure -- but say so in the unsettled list, naming which aspect it nearly
fit and what the aspect set is missing, because that is what sharpens the aspects
next time.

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

    [{{"id": "2607.14647", "verdict": "in", "flag": "memory-write", "why": "cross-request draft pruning with a runtime cost table"}}]

`flag` is carried by every `in` and is one of the aspect slugs above, or `other`.
An `out` carries no `flag` at all: it was not kept, so there is nothing to file.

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


def _ids(seq):
    """Sort ids, tolerating a verdict that has none.

    A verdict with no `id` is itself a finding this file already reports, and
    `check` promises to lay out every defect and THEN fail. Sorting a mix of
    strings and None raises TypeError, which would kill the report before it
    printed and leave the operator with a traceback instead of the list of
    problems. Missing ids sort last, where they read as the anomaly they are.
    """
    return sorted(seq, key=lambda i: (i is None, i or ""))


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
            "  The criterion is settled with the owner through superpowers:brainstorming\n"
            "  and written into the vault STATUS verbatim. Without it there is nothing to filter against,\n"
            "  and a run that derives one from the original request writes one broader\n"
            "  than what was asked." % path)
    return m.group(1).strip()


_ASPECT = re.compile(r"^-\s+([a-z][a-z0-9-]{1,23})\s*:\s*(\S.*?)\s*$", re.M)

_ASPECT_ERR = """\
%s: this line in `## aspects` is %s:

    %s

  Every non-blank line in the section is one aspect, written as

    - <slug>: <one sentence defining it>

  with the slug matching [a-z][a-z0-9-]{1,23} (lowercase, hyphens, 2-24 chars)
  and each slug appearing once. Fix the line rather than dropping it: an aspect
  this script cannot read is one the prompt would not carry, and the papers that
  belong to it would land silently on `other` with nothing downstream noticing."""


def _aspects(path, strict=False):
    """Pull the `## aspects` section out of a vault STATUS.md, as (slug, definition).

    The section is optional and an absent one returns []: vaults frozen before
    aspects existed must keep verifying, and a run that has not settled its
    aspects yet is not a broken run.

    `strict` rejects the file when a non-blank line inside the section does not
    take the `- <slug>: <definition>` form, or when a slug repeats. Skipping a
    stray line is the silent drop this whole skill exists to prevent, and at the
    aspect layer it is invisible in every direction: the owner declares three
    aspects, the prompt carries two, that class of paper all lands on `other`,
    and `check` passes because `other` is a legitimate flag. Nothing anywhere
    says a number went missing. So `prompt` reads strictly -- it is the cheapest
    stage, before any executor is dispatched, and it is the text the owner is
    about to approve, which must say what they wrote.

    `check` does not raise ON UNREADABLE LINES: it reports them as
    `aspects_unreadable`, reports repeated slugs as `aspects_duplicate`, and fails
    `ok`. It does raise on one thing, before reading anything else -- being
    pointed at a STATUS that declares no aspects at all, which is a caller error
    rather than a finding about the data. The asymmetry on defects is deliberate:
    `prompt` writes a file the owner is about to approve, so it stops before
    writing, while `check` is a report and its job is to lay out every defect at
    once and then fail.

    Conventionally the section sits ABOVE `## criterion`, so that the criterion
    is the last section and its extent is unambiguously "heading to EOF". That is
    a convention, not a hash requirement: `_criterion` strips what it captures,
    so a section added after it does not change the criterion text or its hash.
    What DOES move the hash is a `## ` heading inserted into the middle of the
    criterion body, and that is true of any heading, not of aspects in particular.
    """
    _, entries, unreadable = _read_aspects(path)
    if strict and unreadable:
        raise SystemExit(_ASPECT_ERR % (path, "not a readable aspect", unreadable[0]))
    if strict:
        seen = set()
        for slug, _d, raw in entries:
            if slug in seen:
                raise SystemExit(_ASPECT_ERR % (
                    path, "a redefinition of the slug `%s`" % slug, raw))
            seen.add(slug)
    return [(slug, d) for slug, d, _raw in entries]


def _read_aspects(path):
    """(section_present, [(slug, definition, raw line)], [unreadable line, ...]).

    The three are separated because each is a different fact and each has its own
    consumer. Absent section: a vault that declares no aspects, which is legal.
    Unreadable lines: aspects the owner declared and this script could not carry,
    which is never legal and must be named by the raw line -- an unparsed line has
    no slug to report it under.
    """
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"^##\s+aspects\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return False, [], []
    entries, unreadable = [], []
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        g = _ASPECT.match(line)
        if g:
            entries.append((g.group(1), g.group(2), line.strip()))
        else:
            unreadable.append(line.strip())
    return True, entries, unreadable


def _criterion_hash(criterion):
    return hashlib.sha256(criterion.encode("utf-8")).hexdigest()[:12]


def _shown_path(status_path):
    return status_path + ".shown"


def cmd_prompt(a):
    """Generate the triage prompt from the criterion, and record what it was built from.

    Generated rather than written, because a hand-written prompt is where a run
    drifts back to reasoning from the owner's original sentence. Four passes over
    one record set returned 19 / 17 / 12 / 17 in-scope that way.

    The `## aspects` section is read strictly here and nowhere else: this is the
    text the owner is about to approve, so it has to carry every aspect they
    declared. A line this script cannot parse fails the command instead of
    quietly shrinking the aspect set.
    """
    criterion = _criterion(a.status)
    aspects = _aspects(a.status, strict=True)
    body = PROMPT.format(
        criterion=criterion,
        aspects="\n".join("- %s: %s" % (slug, d) for slug, d in aspects) or
        "(none declared in this vault: every `in` takes the flag `other`)")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(body)
    else:
        sys.stdout.write(body)
    with open(_shown_path(a.status), "w", encoding="utf-8") as fh:
        fh.write(_criterion_hash(criterion) + "\n")
    sys.stderr.write(json.dumps({"criterion_chars": len(criterion),
                                 "aspects": len(aspects),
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

    `--aspects` opts the aspect flags into the same integrity statement: an `in`
    with no flag, an `in` under a slug the vault never declared, and an `out`
    carrying a flag it has no business carrying. All three are counted in papers,
    not in verdicts, so they read on the same scale as every other count here.
    Opt-in because a vault frozen before aspects existed has no flags and is not
    thereby wrong; without the flag nothing about `flag` is read at all.

    It also reports the aspect SECTION's own defects, not just the papers'. An
    aspect line this script cannot read is one the prompt never carried, and if
    no verdict happens to carry that slug there is otherwise nothing to notice:
    `aspects` comes back one shorter than the owner wrote and every count says
    fine. Editing `## aspects` moves no criterion hash, so that edit can happen
    after `prompt` and `split` have been approved, with no gate in between --
    which makes this the one place it can still be caught before handover.
    """
    recs = _load(a.records)
    want = {r["id"] for r in recs}
    canary = set()
    if a.canaries:
        canary = set(_load(a.canaries).get("canaries", []))
    verdicts = _load(a.verdicts)
    if isinstance(verdicts, dict):
        verdicts = verdicts.get("verdicts", [])
    known, unreadable, dup_slugs = None, [], []
    if a.aspects:
        present, entries, unreadable = _read_aspects(a.aspects)
        # A heading with nothing under it declares no aspects, which is exactly
        # how `prompt` reads it. Only a section with no LINES at all lands here:
        # a section whose lines are all unreadable declares aspects this script
        # failed to read, which is a finding about the file (`aspects_unreadable`)
        # and not a caller error, so it goes on to be reported below.
        if not present or not (entries or unreadable):
            raise SystemExit(
                "%s declares no aspects%s.\n"
                "  --aspects points at the STATUS.md that DECLARES the aspects, and this\n"
                "  one declares none. Checked against an empty set, every correctly\n"
                "  flagged paper in the file would come back as `flag_unknown`: a\n"
                "  caller's mistake rendered as hundreds of findings about the data."
                % (a.aspects, "" if present else " (no `## aspects` section)"))
        seen = set()
        for slug, _d, _raw in entries:
            if slug in seen:
                dup_slugs.append(slug)
            seen.add(slug)
        known = seen | {"other"}
    by_id, dupes, bad_verdict, no_why = {}, [], [], []
    # Keyed by id, not appended per verdict: a canary carries one verdict per
    # batch by design, and a per-verdict list would report five flagless papers
    # across three batches as fifteen. Every other count here is papers.
    flag_missing, flag_unknown, flag_on_out = set(), {}, {}
    for v in verdicts:
        i = v.get("id")
        if v.get("verdict") not in VERDICTS:
            bad_verdict.append({"id": i, "verdict": v.get("verdict")})
        if len((v.get("why") or "").strip()) < WHY_MIN or is_shrug(v.get("why")):
            no_why.append(i)
        if known is not None:
            flag = (v.get("flag") or "").strip()
            if v.get("verdict") == "in":
                if not flag:
                    flag_missing.add(i)
                elif flag not in known:
                    flag_unknown.setdefault(i, set()).add(flag)
            elif v.get("verdict") == "out" and flag:
                # An `out` was not kept, so there is nothing to file it under.
                # A flag here means the executor read the contract loosely, and
                # the verdict it attached the flag to is worth re-reading.
                flag_on_out.setdefault(i, set()).add(flag)
        if i in by_id:
            if i not in canary:
                dupes.append(i)
            by_id[i].append(v)
        else:
            by_id[i] = [v]
    missing = _ids(want - set(by_id))
    extra = _ids(set(by_id) - want)  # an id nobody enumerated = hallucinated
    disagreements = []
    for i in _ids(canary & set(by_id)):
        calls = [v.get("verdict") for v in by_id[i]]
        if len(set(calls)) > 1:
            disagreements.append({"id": i, "calls": {c: calls.count(c) for c in sorted(set(calls))}})
    kept = [i for i, vs in by_id.items() if vs[0].get("verdict") == "in"]
    no_why = _ids(set(no_why))
    report = {
        "records": len(want),
        "verdicts": len(by_id),
        "missing": missing[:50],
        "missing_total": len(missing),
        "extra": extra[:50],
        "extra_total": len(extra),
        "duplicate_ids": _ids(set(dupes))[:50],
        "bad_verdict": bad_verdict[:50],
        "no_why": no_why[:50],
        "no_why_total": len(no_why),
        "in_scope": len(kept),
        "out_of_scope": len(by_id) - len(kept),
        "canaries": _ids(canary),
        "canary_disagreements": disagreements,
    }
    if known is not None:
        def _flagged(d):
            return [{"id": i, "flags": sorted(d[i])} for i in _ids(d)]

        report["aspects"] = sorted(known - {"other"})
        report["aspects_duplicate"] = sorted(set(dup_slugs))
        report["aspects_duplicate_total"] = len(set(dup_slugs))
        # By raw line, because an unreadable line has no slug to report it under.
        # Without this, an aspect lost to a typo is invisible here whenever no
        # verdict happened to carry its slug: `aspects` would just be one shorter
        # than what the owner wrote, and nothing would say so.
        report["aspects_unreadable"] = unreadable[:50]
        report["aspects_unreadable_total"] = len(unreadable)
        report["flag_missing"] = _ids(flag_missing)[:50]
        report["flag_missing_total"] = len(flag_missing)
        report["flag_unknown"] = _flagged(flag_unknown)[:50]
        report["flag_unknown_total"] = len(flag_unknown)
        report["flag_on_out"] = _flagged(flag_on_out)[:50]
        report["flag_on_out_total"] = len(flag_on_out)
    report["ok"] = not (missing or extra or dupes or bad_verdict or no_why
                        or flag_missing or flag_unknown or flag_on_out
                        or unreadable or dup_slugs)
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
    c.add_argument("--aspects", default="", help="the vault STATUS.md carrying `## aspects`; opts the `in` flags into the check")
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
