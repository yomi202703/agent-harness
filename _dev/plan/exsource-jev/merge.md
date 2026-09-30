# Phase 6: how the merge folds, in full

This file is Phase 6's "How it merges" section of `_dev/plan/exsource-jev.md`, lifted out
unchanged. The phase names the four stages and what each decides; the derivations, the
vendor-cookbook citation and the reasoning behind the missing-body path live here, because a
phase carrying them sits past grill-plan's 200-line cap (SKILL.md, "Task right-sizing").

## The four stages, verbatim

**How it merges**, in three stages, cheapest first:
1. **URL identity, in code.** `canon.key` on `url`, then on `terminal-url`. Where two docs
   share either key they are the same document and the merge is free. This is the layer
   exsource already has (`run.py:408 fingerprint_urls`, `:437 url_dup_of_known`) and it is
   kept unchanged — the owner's 「もちろんurlは前提だが」.
2. **Primary-source folding, in code.** Where doc A's `terminal-url` canon-keys to doc B's
   `url`, A is a pointer to B: B survives and A folds into it. **A's canon key** — not its
   `why` — is what goes on B's `merged-from`, because `merged-from` is a list of canon keys
   everywhere else in this plan and Phase 8's done-criteria (1) assertion looks each entry
   up as one. A's `why` is carried on B's `merge-evidence` row for that key, in the `why`
   field of `{"key", "score", "confidence", "read-body", "why"}`, which is where the trail
   belongs and where nothing indexes it. This is the 「そのさきを把握してそこからurl除去」
   case, and it costs nothing because Phase 4 already resolved every `final_url`.
3. **Claim identity, by jev.** Only for the pairs the first two stages left apart. Code
   blocks the candidate pairs first — same row, or overlapping title tokens, or published
   within 14 days of each other — so the number of jev calls is bounded by the block, not
   by `n²`. Each surviving pair goes to one `jev match` call over the two claim spans.
   `jev match` returns one of its own three decisions — `same`, `unclear`, `different` —
   and this plan does not rename them: `same` merges, `different` does not, and `unclear`
   is the one that costs a second call. On `unclear`, or on `same` under confidence 0.6,
   the pair is re-asked with the first 2000 characters of each `material.body` appended to
   the state. **A body path that does not resolve to a file is not an error**: the doc's
   `material.body` is resolved against `jevenv.material_dir(run_id, doc["source"])` and, if
   either side is missing, the second call is made with the two claim spans alone and the
   pair's `merge-evidence` row records `read-body: false`. A run whose material root was
   cleaned, and the fixture run in this phase's own Validation, both take that path; a
   `cluster` that raised on a missing file would make the merge depend on disk state
   nothing downstream guarantees. That second call is the only **judgement** that reads a persisted body, and
   it is what makes Phase 4's persistence worth its disk. One other reader exists and is
   not a judgement: Phase 7b's `main_unread` leakage clause diffs the bodies against what
   main wrote. 「残した材料を読むのは統合判定のjevだけ」 excludes main, not the gate.

   This shape is the vendor's, not ours: shelf row
   `r-20260922-exsource-jev-literature-002`,
   `docs.typesafe.ai/cookbooks/entity_alignment`, crawler date 2026-09-20. Its claim, quoted
   as the row carries it: "Shipped cookbook for typed duplicate detection without requiring
   a shared URL: one Score (different / related / same) plus field Nouls per candidate pair,
   ThreadPoolExecutor over 450 Magellan beer pairs, nearest-level routing with no fitted
   threshold." An earlier draft quoted that row as also saying **blocking is done in code
   before the model is called**. It does not say that, and the distinction matters because
   this is the sentence the whole stage-1/stage-2 design leans on. What the source supplies
   is: one Score per candidate pair, three levels, nearest-level routing, no fitted
   threshold, and a candidate set of 450 pairs that reached the model already narrowed.
   **Blocking in code before the call is this plan's own choice**, not the cookbook's
   instruction — a defensible one, and stated here as a choice. Two texts that cite no
   source and use unlike wording are exactly the case it is written for, which is the
   owner's 「ソース言及なしだったり変な表現しているけど実際は同じことを言っている」.
4. **Survivor selection, in code.** Within a cluster the survivor is, in order: the
   doc whose `primacy` is `self_primary`; else the doc whose `url` another member points
   at; else the best
   grade; else the earliest `published`; else the lexically smallest canon key — a total
   order, so the result does not depend on input order and `test_merge.py` can assert it.

## The fixture, and what each cluster proves

`tests/fixtures/merge-cluster.json`:

```json
{"docs": [
  {"source": "community-reddit", "url": "https://reddit.com/r/ml/comments/aa/typed_decisions",
   "terminal-url": "https://arxiv.org/abs/2601.00001", "title": "someone links a paper",
   "claim": "a thread pointing at arXiv 2601.00001", "why": "reddit thread",
   "grade": "C", "published": "2026-01-05", "material": {"body": "reddit-aa.md"}},
  {"source": "literature-arxiv", "url": "https://arxiv.org/abs/2601.00001",
   "terminal-url": null, "title": "Typed Decisions for Agent Pipelines",
   "claim": "a typed decision pipeline cut planner retries by 40% on the authors' benchmark",
   "why": "the paper itself", "grade": "A", "published": "2026-01-02",
   "material": {"body": "arxiv-2601.00001.md"}},
  {"source": "literature-openreview", "url": "https://arxiv.org/abs/2601.00002",
   "terminal-url": null, "title": "Schema-Constrained Judgement",
   "claim": "constraining the answer to an enum lifted inter-run agreement to 0.91",
   "why": "independent group, same finding", "grade": "A", "published": "2026-02-11",
   "material": {"body": "arxiv-2601.00002.md"}},
  {"source": "blog-eng", "url": "https://acme.dev/blog/enum-judgement",
   "terminal-url": null, "title": "We switched our judge to an enum",
   "claim": "enum-constrained judging reached 0.91 agreement between runs",
   "why": "same claim, different wording, no shared citation", "grade": "B",
   "published": "2026-02-20", "material": {"body": "acme-enum.md"}},
  {"source": "code-github", "url": "https://github.com/acme/solo", "terminal-url": null,
   "title": "solo", "claim": "a tool nothing else in this fixture mentions",
   "why": "the lone document", "grade": "B", "published": "2026-06-15",
   "material": {"body": "solo.md"}},
  {"source": "chinese-zhihu", "url": "https://zhihu.com/question/1001",
   "terminal-url": null, "title": "\u6709\u5173\u7c7b\u578b\u5316\u5224\u65ad\u7684\u8ba8\u8bba",
   "claim": "\u679a\u4e3e\u7ea6\u675f\u628a\u4e00\u81f4\u7387\u63d0\u5230 0.91",
   "why": "same fact, Chinese", "grade": "B", "published": "2026-05-04",
   "material": {"body": "zhihu-1001.md"}},
  {"source": "chinese-csdn", "url": "https://blog.csdn.net/x/article/details/2002",
   "terminal-url": null, "title": "\u7c7b\u578b\u5316\u5224\u65ad\u7684\u4e00\u81f4\u7387",
   "claim": "\u7ed3\u6784\u5316\u8f93\u51fa\u540e\u4e00\u81f4\u7387\u4e3a 0.91",
   "why": "same fact, Chinese, second row", "grade": "B", "published": "2026-05-06",
   "material": {"body": "csdn-2002.md"}},
  {"source": "community-lobsters", "url": "https://acme.dev/notes/typed-decisions",
   "terminal-url": "https://arxiv.org/abs/2601.00001", "title": "second pointer, same primary",
   "claim": "a note pointing at arXiv 2601.00001", "why": "second pointer, same primary",
   "grade": "C", "published": "2026-01-09", "material": {"body": "acme-notes.md"}}],
 "expect": {"pointer": "https://reddit.com/r/ml/comments/aa/typed_decisions",
            "primary": "https://arxiv.org/abs/2601.00001",
            "same-claim": ["https://arxiv.org/abs/2601.00002",
                           "https://acme.dev/blog/enum-judgement"],
            "unmerged": "https://github.com/acme/solo",
            "cjk": ["https://zhihu.com/question/1001",
                    "https://blog.csdn.net/x/article/details/2002"]}}
```

Every doc carries a `source` and a `material.body`, because a body path is resolved as
`jevenv.material_dir(run_id, doc["source"]) / doc["material"]["body"]` and a cluster routinely
spans two rows. The four clusters cover one stage each plus the skip:

- **`pointer`/`primary`** — a **stage-2** fold on a url relation (stage 2 is the
  `terminal-url`-to-`url` case; stage 1 is shared-key identity): the reddit doc's `terminal-url`
  is the arXiv doc's `url`. The eighth doc is a **second** pointer at the same paper, so the
  cluster is three documents folding to one. Two pointers and not one on purpose: a fold written
  to *replace* the survivor's `merged-from` rather than append to it passes with a single pointer
  and loses a key here — and Phase 8's reach test (d) reads `merged-from`, so a lost key is a pick
  the run reached being scored as missed.
- **`same-claim`** — the stage-3 fold the criterion is about: `arxiv/2601.00002` and
  `acme.dev/blog/enum-judgement` word the same 0.91 finding differently, neither body cites the
  other or a url the other cites, and their `canon.project_key`s differ. **The dates are nine days
  apart on purpose.** Stage 3 only sees pairs code blocked in — same row, overlapping title tokens,
  or published within 14 days — and this pair is on two different rows and shares no title token
  *by construction*, because unlike wording is the whole case the criterion is about. Date
  proximity is therefore the only predicate that can admit them, and an earlier draft had them
  eighteen days apart, which meant the fixture's central pair never reached a `jev match` call at
  all. Their bodies must also share **no** url: this is the one pair whose `independent: true` the
  whole of done_criteria (1) rests on.
- **`unmerged`** — `github.com/acme/solo`, a claim nothing else in the fixture makes, **dated
  2026-06-15 and titled so that it shares no token with anything**. That is deliberate: if it were
  blocked with another document it would reach a stage-3 call, and `unmerged` — a CODE-group check
  — would then depend on the live model answering `different`. Placed outside every block, it is
  decided in code.
- **`cjk`** — two `chinese-` rows stating the same fact in Chinese. G12 skips the body call, the
  two documents stay separate, the survivor carries `merge-skipped: "cjk"`, and **no jev call is
  made for that cluster at all**.

**Exactly two pairs reach the blocking stage, and that is a property of the fixture, not an
accident.** Every date and every `source` above is chosen so that the code block admits the
`same-claim` pair and the `cjk` pair and nothing else: no two documents outside those pairs share a
row, share a title token, or fall within 14 days of each other, once the stage-2 cluster has
folded. So the fixture costs **one** `jev match` call — the `same-claim` pair — with the `cjk` pair
reaching the block and being skipped there. An earlier draft had four extra pairs blocked in, which
made `count` and `unmerged` depend on the live model answering `different` four times: both are
CODE-group checks and neither may turn on a model answer. When editing this fixture, re-derive the
block before trusting it — same row, overlapping title token, or 14 days.

A related detail the stage-3 description leaves loose and this fixture cannot: **a title token is
casefolded and at least four characters**. Without a floor, `to` and `a` are tokens, and two
unrelated documents block on an article. That is not a signal, and the blocking rule is there to
bound the call count, not to widen it.

Naming each outcome by url is what lets `phase6.sh` assert the Acceptance by name; counting
survivors would pass against an implementation that folded the wrong pair.

`tests/fixtures/merge-bodies/` holds one `.md` per `material.body` the fixture names,
basename-matched to the path on the doc: `reddit-aa.md`, `arxiv-2601.00001.md`,
`arxiv-2601.00002.md`, `acme-enum.md`, `solo.md`, `zhihu-1001.md`, `csdn-2002.md`,
`acme-notes.md`. Two constraints on their contents, and no others: the `same-claim` pair's two
bodies cite no url in common (else the pair is not independent and the fixture cannot prove the
criterion), and the `pointer` bodies do carry the url their `terminal-url` names (else stage 1
has nothing to fold on).

## merge.json, in full

Two facts the phase points here for.

**Neither optional key may be dropped on the wired path.** `capped` and the per-cluster
`skipped` are written only by the two "When it does not work" branches that produce them and
are absent otherwise. Nothing in this plan reads either one, and Phase 7's writer preserves
whatever keys the file already carries rather than rebuilding it, so an executor who decided
they were dead weight would be removing the only record those two branches leave.

**Why Phase 8 reads `new.json` and not this file.** `key` is assigned in `cmd_wave`'s keying
loop (`run.py:1607`), which runs *after* the merge call at 1556. The documents written here
therefore carry no `key` at all, and an index built over them would be empty — Phase 8's
check (1) and its pick-reach test both look documents up by key, so both would silently find
nothing. Both files hold the same documents; only `new.json` holds them keyed. An executor
writing only one of the two top-level keys breaks the other consumer without an error, which
is why both are named in Produces and Phase 7 writes the pair.


  - `<shelf>/runs/<run-id>/waves/<nn>/merge.json` — **both shapes in one file**, because
    two consumers read it and they read different things:
    `{"clusters": <merge.report's list>, "docs": <merge.cluster's documents>}`, plus
    two keys written **only** by the two "When it does not work" branches that produce
    them and absent otherwise, declared here because a branch that records a fact into a
    file whose shape does not hold it has recorded nothing:
    `"capped": {"kept": <int>, "dropped": <int>}` at the top level, copied straight from
    `merge.cluster`'s `stats["capped"]`; and `"skipped"` on the **cluster** entry inside
    `clusters`, as `"skipped": "cjk"`, which `merge.report` put there because CJK skipping
    is decided per cluster (G12) and a file-level key could not say which one was skipped. Both are read by
    nobody in this plan and exist for the person reading the run afterwards; Phase 7's
    writer preserves whatever keys the file carries rather than rebuilding it from the
    two it names, so neither can be dropped on the wired path.
    `merge.py` and any human read `clusters`; `docs` is what `--apply` writes back into
    the wave's payloads, and it is the only place the `merged-from` / `merged-into` fields
    exist before Phase 7's widened whitelist carries them into `new.json`. **Phase 8's
    check (1) reads `new.json`, not this file**, and so does its pick-reach test: `docs` is
    here for `--apply`, and a reader that took it as the merge record would be reading a
    per-wave staging file instead of the one the wave boundary preserved.
    Phase 8's check (1) does **not** read this file: it reads
    the wave's `new.json`, because `key` is assigned in `cmd_wave`'s keying loop
    (`run.py:1607`, `key, seen = doc_key_seen(doc, index)` — 1608 is the
    `if not key or key in seen_keys` guard, not the assignment) which runs *after* the
    1556 merge call, so the documents in
    `merge.json` carry no `key` and an index over them would be empty. Both files hold the
    same documents; only one of them holds them keyed. An executor writing only one of the two keys breaks the
    other consumer silently, so both are named here and Phase 7 writes the pair.

## merge.cluster, in full

  - `merge.cluster(docs: list[dict], run_id: str, run_dir: Path) -> tuple[list[dict], dict]`
    — the clustered docs and a stats dict, in that order. `run_id` resolves the material root (`jevenv.material_dir`); `run_dir`
    is the shelf's `runs/<run-id>/` and is a **separate** argument because the two are
    different trees and neither is derivable from the other. Stage 3's `jev match` calls
    run under `jevenv.worker_env(base_url=jevenv.merge_base_url())` — the one call site in
    the plan that passes that argument, and it passes `None` on every machine where the
    variable is unset, which is every machine but the Apple-silicon local route — and are
    recorded with
    `jevenv.log_call(run_dir, 'jev', argv, seconds, exit_code)`, the same as every other
    jev call in the plan: unfenced they would carry the ambient API keys past G3, and
    unlogged they would be missing from the evidence done_criteria (3) is read off, which
    is the file Phase 8's check (3) decides on.
    Each survivor gains `merged-from: [<canon key>, ...]` (empty list when it merged with
    nothing) and `merge-evidence: [{"key": "<canon key>", "stage": 1|2|3,
    "independent": bool, "score": "same"|"unclear",
    "confidence": float, "read-body": bool, "why": "<the folded doc's own why>"}]`, where
    `read-body` says whether the pair needed the second, body-reading call and `why` is the
    folded document's trail — `merged-from` holds canon keys only, so the prose lives
    here.
    `stage` is which of the three stages below folded the pair, and `independent` is the
    field done_criteria (1) is decided on. Both are written **here** and not derived later,
    because this is the only place both bodies are in hand: a reader downstream would have
    to open two material files to recompute what this function already knows.
    `independent` is computed in code, never by jev, and only on a `stage: 3` row — stages
    1 and 2 fold on a url relation, so they are `independent: false` by construction. It is
    `true` when **all three** hold between the two documents: neither body contains the
    other's `canon.key` or its bare url, `canon.project_key` differs or is `None` on both,
    and **the two bodies cite no url in common** — `re.findall(r'https?://\S+')` over each
    body, **each hit stripped of trailing `.,;:)]>"'` before `canon.key`**, the two key sets
    disjoint. The strip is not cosmetic: `canon.key` does not remove sentence or Markdown
    punctuation, so the same citation written bare in one body and parenthesised or
    sentence-final in the other keys differently, the sets look disjoint, and the pair is
    declared independent when it is not — the wrong direction for a test that must not answer
    `true` too easily. The third test reads the bodies,
    not a `source-urls` field: `source-urls` is a shelf-*row* key, the one
    `sources_fetchable` joins on, and no document this plan produces carries one — Phase 4's
    document keys are `DOC_KEYS` (`url`, `grade`, `why`, `master`, `terminal-url`,
    `needs-chase`, `published`, `updated`) plus `api`, `title`, and the four Phase 4 adds:
    `primacy`, `points-at`, `facets-matched`, `material`. A test written over doc `source-urls` would compare two empty sets
    and answer `true` for every pair, which is the single way done_criteria (1) could be
    satisfied by a run that never demonstrated it. That is 「互いにリンクも出典も無い」 as
    three tests over text this function has already loaded. A pair that fails any of them is
    folded exactly as before and simply carries `independent: false`. No doc is deleted: a merged doc is marked
    `merged-into: "<canon key>"` and dropped from the ranked list, so the record still
    shows what was folded.
    A survivor also carries `merge-skipped: "cjk"` when G12 skipped the body call for its
    cluster, and carries no such key otherwise. It sits on the survivor because G12 decides
    per cluster and the survivor is the cluster's one durable document — `merge.report` is
    handed documents and nothing else, so without this field it would have to re-decide
    G12 to emit the `skipped` key its own shape declares, which is the second clustering
    that interface forbids.
    The second element is `stats`: `{}` on an ordinary run, and
    `{"capped": {"kept": <int>, "dropped": <int>}}` when the 400-pair cap fired, counting
    stage-3 pairs and not documents. It is a second return value rather than a key on a
    document because the cap is a property of the wave and of no single doc, and because
    Phase 7 has no other carrier for it: a `cluster` that returned documents alone would
    leave that branch recording a fact into a file it had no way to reach.
