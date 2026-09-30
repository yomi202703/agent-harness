# Phase 7 and 7b: the wiring specifications

This file holds the per-line edit specifications for the two wiring phases of
`_dev/plan/exsource-jev.md`, lifted out of them unchanged. Each phase names the call site
and the invariant its edit establishes; the before/after and the reason each line is that
line and not another live here, because a phase carrying them all sits past grill-plan's
200-line cap (SKILL.md, "Task right-sizing").

Read the section for the edit you are making. Nothing here adds a requirement the phase
does not state; it is the same text, at more length.

## run.py: the nine edits

- modify `~/.claude/skills/exsource/scripts/run.py`:
  - replace the wave-0 `wanted` line at 1272-1273 with the `wave`-field read G16 spells
    out **including its `or {"shelf"}` arm**, so wave 00 reaches `web-chatgpt` and the
    legacy table, which carries no `wave` field, is unaffected;
  - make `if wave_n == 0: continue` the first statement of `chase_prep`'s loop at 1397,
    so wave 0 generates leads without firing a chase worker per pointer (G16);
  - **fold the owner's x leads into `community-x-chase`'s pointer file**, which is the one
    place `x-leads.json` enters a run (G17) — **after `chase_prep`'s loop ends, never inside
    it**. Measured 2026-09-25: that loop is `for row in to_dispatch:` (`run.py:1397`);
    `cmd_wave` `continue`s a **partner** before `to_dispatch` (`run.py:1283-1284`) and
    `skips`+`continue`s a **stub** beside it; `community-x-chase` is `status: partner` and
    G19 makes `community-x` `status: stub`. So no iteration of that loop corresponds to the
    x lane at all, and a draft that wrote the condition inside it
    (`if row["id"] == "community-x-chase" and wave_n == 1:`) produced a branch that could
    never be true — the owner's leads had no path into a run. The owner ruled on 2026-09-25
    (option A) that G19 stands and `run.py` gains the arm instead.

    Edit 3 is **two insertions**, in two different places, and the order matters.

    **3a, the guard, at the top of `cmd_wave`** — immediately after the `QUERIES-MISSING`
    return at `run.py:1259`, and therefore **before `load_sources()` and before any dispatch**:
    ```python
    X_HOSTS = ("x.com", "twitter.com", "mobile.twitter.com")   # module level

    def _lead_host(url: str) -> str:                           # module level
        h = (urlparse(url).hostname or "").lower().rstrip(".")
        return h[4:] if h.startswith("www.") else h

    # in cmd_wave, right after the QUERIES-MISSING return
    for lead in load_json_optional(rd / "x-leads.json", []):
        if _lead_host(lead.get("url", "")) in X_HOSTS:
            return die(2, f"LEAD-X-URL {lead['url']}")
    ```
    This is what makes G17 a property of the code: a lead whose host is x never becomes a
    pointer, so no worker can be handed an x page even if the owner pastes one by mistake. It
    sits at the **top** and not beside the fold because the fold runs after the wave's rows have
    been dispatched — a guard down there would refuse the lead only once a wave of workers had
    already been paid for, six times over in the Validation's loop.

    `run.py` gains `from urllib.parse import urlparse` at its import block. Four properties of
    `_lead_host`, each closing a way an equivalent url gets through: `hostname` rather than
    `netloc` (which carries `user@` and `:port`), `.lower()` (a url may be written `X.CoM`),
    `.rstrip(".")` (`https://x.com./p` is the same host fully qualified), and the `www.` strip
    applied **after** both. `canon.key` is deliberately **not** used for the test — measured
    2026-09-27, `canon.key("https://x.com/someone")` is `x.com/someone` and only a
    `/status/<id>` url keys as `x:<id>`, so a key test lets a profile or search url through.
    The host set is the one `canon._x_id` recognises (`canon.py:87`, read 2026-09-27).

    **3b, the fold**, a **synthetic prep appended to `chase_prep`** after the loop, so the job
    builder at 1469 and the absorber at 1488 both handle it with no third loop:
    ```python
    if wave_n == 1:
        leads = load_json_optional(rd / "x-leads.json", [])
        if leads:
            pointers = [{"url": lead["url"], "from-post": "owner",
                         "why": "owner-supplied x lead (G17)"} for lead in leads]
            ppath = disp_dir / "community-x-chase.pointers.json"
            write_json(ppath, pointers)
            brief = disp_dir / "community-x-chase.brief.md"
            render_brief("community-x-chase", qtext, focus, None, ppath, brief, since=since)
            chase_prep.append({"sid": "community-x-chase",
                               "partner_id": "community-x-chase",
                               "shared": False, "pointer_only": True,
                               "file_stem": "community-x-chase",
                               "pointers": pointers, "brief": brief,
                               "held_skips": [], "lead_only": True})
    ```
    The owner's ruling of 2026-09-27 (option A, said#37) is what the refusal implements: the
    file carries **the primary source each post points at**, not the post, so the lead a worker
    opens is already the artefact the outcome slot says it must judge, and out_of_scope's
    「jevワーカーがxを閲覧すること」 holds without anyone having to remember it.

    `sid` is `community-x-chase` and **not** `community-x`: the documents this returns were
    fetched by the partner, and attributing them to a row that dispatched nothing would put a
    stub's id on every one of them in `new.json`. `shared` is `False` because `file_stem` is
    the bare partner id (`shared` is `partner_id == "web-chase"` at 1408). `from-post:
    "owner"` and not a post url, because the owner is where the pointer came from and a
    fabricated source url would be a claim about a page nothing opened.

  - **the lead-only prep's chase documents are appended to `candidates`, not swapped into
    it** — the second edit the owner's option A buys, and the one an executor is most likely
    to miss. The absorber's replacement loop (1490 onward) walks `candidates` and swaps each
    `(sid, doc)` whose `doc["needs-chase"]` is true for its terminal document. An owner lead
    has **no such candidate**: nothing searched x, so there is no pointer document in
    `candidates` to replace, and the loop would leave `replaced` identical to `candidates`
    while the chase's documents were discarded. For a prep carrying `lead_only`, each chase
    document is appended as a new `("community-x-chase", doc)` pair instead. **It is an
    append after the loop, not an assignment**: the absorber initialises
    `replaced: list[tuple[str, dict]] = []` at `run.py:1522`, fills it inside the loop, and
    assigns `candidates = replaced` at 1556. Writing `replaced = list(candidates) + [...]`
    anywhere in between either gets clobbered by the 1522 initialiser or throws away every
    substitution the loop just made — an earlier draft of this file said exactly that and was
    wrong. The statement goes between the loop's end and 1556:
    ```python
    # after the `for cand_sid, doc in candidates:` loop, before `candidates = replaced`
    if prep.get("lead_only"):
        replaced += [("community-x-chase", d) for d in chase_docs]
    ```
    A `lead_only` prep's own pass through the loop adds nothing of its own, because no
    candidate carries its `sid` — which is why the append is the whole of its effect.
    Everything downstream is unchanged: Phase 4 step 7 builds
    `cand = {"url": p["url"], "anchor": None}` from each pointer and steps 4, 5 and 6 judge
    the terminal artefact, so **no new code reads these urls**, and `merge.cluster` at 1556
    folds them with every other document. The row is `community-x-chase` and not a new row
    because its registry route already reads "Consumes destination URLs from community-x
    needs-chase pointers; do not search X again" — a chase that never searches x is exactly
    what an owner-supplied lead needs. `load_json_optional` with `[]` is the default, so a run
    with no `x-leads.json` appends nothing and every wave behaves as it does today.
    A lead whose url is itself the primary artefact (the owner pasted a repository rather
    than a post) needs no special case: Phase 4's `primacy: "self_primary"` path (Phase 5)
    marks it
    `needs-chase: False` with `terminal-url` equal to its own url, and it is judged in place;

    `test_wiring.py` asserts both edits over a `tmp_path` run dir with no candidates at all,
    which is the case that separates them: with an `x-leads.json` present and `wave_n == 1`,
    `community-x-chase.pointers.json` must exist carrying one `from-post: "owner"` entry (edit
    3), and the stubbed chase's document must come back in `candidates` under the `sid`
    `community-x-chase` (edit 4). A third case with no `x-leads.json` asserts the pointer file
    is not created and `candidates` is untouched, so an ordinary run is provably unaffected;
  - call `merge.cluster` **after the chase replacement loop ends**, on the statement
    following `candidates = replaced` at `run.py:1556` (verified 2026-09-24), and **not**
    after `_run_chase_jobs` — that call is at 1485, 1484 is `chase_job_preps.append(prep)`,
    and the loop that swaps each pointer for its terminal document runs 1488-1556. Merging
    before it would cluster unchased pointers and the clustering would then be overwritten
    by the replacement, so the one thing Phase 6 exists to fold would be folded on the
    wrong documents. The call is written out rather than left to the executor, because
    `merge.cluster` takes a bare doc list while `candidates` is a list of `(sid, doc)`
    pairs (`rd` is `cmd_wave`'s own run dir, bound at `run.py:1252`, and is the third
    argument because stage 3's `jev match` calls are logged to `<rd>/api-calls.jsonl`) and after the chase the tuple's `sid` is the **pointer's** row, not the terminal
    document's — guessing the pairing back would decide every `source` in `new.json`:
    ```python
    _merged, _stats = merge.cluster([d for _, d in candidates], run_id, rd)
    _by_id = {id(d): sid for sid, d in candidates}
    candidates = [(_by_id[id(d)], d) for d in _merged]
    ```
    `merge.cluster` returns **every** document it was handed in the first element of its
    pair — survivors and folded alike, the same objects, mutated in place — so identity is
    the pairing and no `source` is invented. `_stats` is the second element and is used
    seven lines below, where `merge.json` is written. It drops nothing, and three other places in this plan depend on that: Phase 6
    says in so many words "No doc is deleted", its own `MERGE-OK` validation looks the
    folded documents up by url, `runhelp.py write-order` omits a document **because** it
    carries `merged-into` (which requires the document to be in `new.json` to be omitted
    from the order), and Phase 8's pick-reach test (d) looks each `merged-from` key up as a
    url a run reached. A `cluster` that returned survivors only would leave every one of
    those reading an empty set, and a pick the run had in fact folded would be reported as
    a miss. What "dropped from the ranked list" means is exactly and only
    `write-order`'s omission; nothing is dropped from the record.
    It must run **before** the keying loop, which opens at `run.py:1606`
    (`for sid, doc in candidates:`; 1607 computes the key, 1608 is the `if not key`
    guard, read 2026-09-24), so the merge keys reach `new.json`
    through the whitelist widened below. Write the report to `waves/NN/merge.json` in the
    shape Phase 6 declares — `{"clusters": [...], "docs": [...]}`, **plus whatever
    optional keys that wave produced**: `capped` at the top level is `_stats["capped"]`
    from the `merge.cluster` call above, written when that dict is non-empty and the key
    omitted when it is empty; a cluster's `skipped` is already on its `merge.report` entry
    and reaches the file by being written out with it. So a capped or CJK-skipped wave
    says so on the wired path —
    the same file `merge.py --apply` writes, because Phase 8 reads that file and the wired
    path is the only one a real run takes;
  - change `format_doc_section`'s claim line at `run.py:743`, which today reads
    `claim = (doc.get("why") or title or "").strip() or title` — the `claim:` line of every
    `explain.md` section is filled from **`why`**. It becomes the doc's own `claim` with
    the old expression as the fallback: `claim = (doc.get("claim") or doc.get("why") or
    title or "").strip() or title`. This is a `run.py` edit and not the `SKILL.md`
    sentence below, and leaving it out breaks the wired run in a way no other target
    catches: `cmd_adopt` takes the shelf row's `claim` from that very line
    (`run.py:2243`, `sec["claim"]`), so the row would carry the composed `why` while the
    wave doc carries the claim span, and `main_unread`'s clause 2 — BLOCK when an adopted
    row's `claim` is not byte-identical to its doc's `claim` — would BLOCK this phase's
    own Acceptance run. The SKILL.md edit says what `rank` does; this line is what makes
    it true.
  - make `cmd_rank` skip the documents `merge` folded, at `run.py:1734-1740`. Today it
    reads every doc in `new.json`, requires `set(order) == set(keys)` and dies
    `ORDER-KEYS` otherwise. `runhelp.py write-order` omits a `merged-into` document **by
    design** (its Produces below), and `merge.cluster` keeps that document in `new.json`
    **by design**, so on any wave that folded anything the two designs collide and `rank`
    exits 2 before this phase's Acceptance can run — and Phase 8 runs the same `rank` on
    both sides. The edit is one split, after `docs` is loaded:
    ```python
    live = [d for d in docs if not d.get("merged-into")]
    ```
    `live` is what the `keys` comparison, the rank assignment and `ranked_docs` read;
    `new_obj["docs"] = docs` still writes the full list back. The equality
    test is **kept** rather than loosened to a subset: a truncated or stale order file is
    exactly what `ORDER-KEYS` is for, and `set(order) != set(live keys)` still catches it.
    Without the split the entry loop also raises `KeyError: 'rank'` on the first folded
    document it reaches (`run.py:1761`, `"rank": doc["rank"]`), and `ranked_docs` would
    sort folded documents to the front with rank 0 and write them into `explain.md` and
    the study guide — the ranked list Phase 6 exists to keep them out of.
    The **`ranking.json` entry loop is the exception and still walks every doc**, because
    `gate.py`'s existing `check_ranking_consistent` (`gate.py:552-578`) BLOCKs unless
    `ranking.entries`' key set equals the key set of every doc in every wave's `new.json`
    — the folded ones included. A `rank` that gave them no entry would exit 0 and then
    fail `gate.py all`, which both Phase 7's Acceptance and Phase 8's `run_side_b` require.
    So a folded document gets an entry like any other, with `"rank": doc.get("rank")`
    (it has none yet) and **`"status": "merged"`** in place of `"live"`. That status is
    what keeps it out of the two places a `live` entry would carry it:
      - `rebuild_ranking` (`run.py:1011-1012`) partitions on `"rejected"`; the partition
        becomes `{"rejected", "merged"}`, so a folded entry sorts to the tail with the
        rejected ones instead of being interleaved with the survivors main reads about.
      - `cmd_adopt` (`run.py:2235`) skips an entry whose status is `rejected` or
        `adopted`; `merged` joins that tuple. Without it a folded document with grade A or
        B is **adopted to the shelf**, which is the merge undone at the last step: two
        rows for one document, and a shelf that does not show the fold the run's own
        `new.json` records.
    `merged` is a new status word and not a reuse of `rejected`, which `run.py:1875` and
    `run.py:1916` write when a document was judged and turned down. A folded document was
    neither judged nor turned down, and a record that said so would be false.
    **Where this is checked.** Nothing in the wired run below can be relied on to fold a
    document — whether a two-wave smoke happens to produce a merge pair is the run's
    business, not the plan's — and `gate.py`'s `check_ranking_consistent` compares key
    sets and never reads `status`, so `gate.py all` prints PASS whether the entry says
    `merged` or `live`. The three consequences are therefore asserted in
    `test_wiring.py`, over a synthetic three-doc wave written into a `tmp_path` run dir:
      1. `cmd_rank` over a `new.json` whose second doc carries `merged-into` exits 0 and
         writes a `ranking.json` whose `entries` key set equals **all three** docs' keys,
         whose three entries **all** carry integer ranks, and whose folded entry carries
         `"status": "merged"` together with a rank strictly greater than either live
         entry's. The `"rank": doc.get("rank")` specified above is the entry's birth
         value and **not** what lands on disk: `cmd_rank` passes the whole entry list
         through `rebuild_ranking` before it writes (`run.py:1777`,
         `entries = rebuild_ranking(entries, order_index)`), and that function closes with
         `for i, e in enumerate(combined, 1): e["rank"] = i` over `live + rejected`
         (`run.py:1025-1027` — 1025 builds `combined`, 1026 is the loop header and 1027
         is the assignment), renumbering every entry including the tail. The folded
         entry's `None` therefore survives only as far as that call, and an assertion of
         `"rank": None` on disk would fail against a correct implementation rather than
         catch a wrong one. `doc.get("rank")` is still the right birth value — it is there
         so the entry loop does not raise `KeyError: 'rank'` on a document the `live`
         split skipped — but nothing downstream reads it, so the test asserts the rank
         `rebuild_ranking` produced and not the one the entry was born with.
      2. `rebuild_ranking` over those entries puts the `merged` one behind every `live`
         one — the same tail the `rejected` ones land in, which is exactly what the
         widened partition buys and what assertion 1's rank comparison reads.
      3. `cmd_adopt` over that ranking, with the folded doc graded `A`, writes **no** row
         whose `source-urls` contain its url, and one row for each live A/B doc.
    A `rank` left writing `live` fails 1 and 3; a `rebuild_ranking` partition left at
    `{"rejected"}` fails 2. That is the whole of the merged-status contract, and it is
    where a fifth gate check would otherwise have to go.
  - widen the `new.json` item whitelist at `run.py:1615-1631` — the `item: dict[str, Any]
    = {` literal at 1615 through its closing brace at 1631, read 2026-09-24 — which today copies a fixed
    set of keys off the payload doc and drops everything else. `source` is already there;
    the four keys Phase 4 adds — `primacy`, `points-at`, `facets-matched` and `material` —
    must be added, or every key Phase 4 produced is discarded at the wave boundary and
    `main_unread`, `sources_fetchable` and `rank`'s claim line all read nothing. The names
    are exactly Phase 4's four and not the older `claim`, `self-primary`, `jev`,
    `extraction_problems` set: `claim` is carried in `why`, `self-primary` became `primacy`,
    and the other two live in `<n>.visit.json`, never on a doc. **Phase 6's three
    merge keys go in the same widening** — `merged-from`, `merged-into` and
    `merge-evidence` — because `merge.cluster` runs at 1556, upstream of this copy, and a
    key this list omits is dropped: without them `new.json` carries no merge record at all,
    Phase 8's check (1) and its pick-reach test (d) both read an empty field, and every doc
    `merge` folded reappears in the ranked list as a survivor. Eight keys are added, not five.

Phase 4's `master` key is **deliberately absent** from edit 8's whitelist: it is already in the
item constructor (`run.py:1624`, read 2026-09-24), and listing it again would be harmless but
would also suggest the other eight were chosen the same way. They were not — each of the eight is
a key nothing else writes into the item.

  - **`chase_prep` writes the `--urls` file, and it is the ninth edit because nothing wrote
    it before.** Phase 7's Validation asserts that `web-chase`, `api-probe` and
    `code-github` are each invoked through the URL-list form with "a `--urls` file whose
    lines are exactly the URLs that row was owed", and Phase 5 hands `code-github` its
    repository URLs "by the URL-list form that `chase_prep` already uses" — but today
    `chase_prep` writes `<dispatch dir>/<file stem>.pointers.json` (`run.py:1449`;
    1448 only builds the path) and the chase reaches its worker as `--pointers`. There is no
    `.urls` file anywhere in `run.py`, so the flag Phase 4 declares had no producer outside
    Phase 9's restoration, which writes its own. The edit lands at **both** write sites, and
    the second is easy to miss: `chase_prep`'s, and the probe's own at `run.py:1573-1577`,
    which builds `api-probe.pointers.json`, renders its brief and calls `run_dispatch`
    **directly** rather than through `chase_prep` — so a `site` or `probe-sites` domain would
    otherwise dispatch the worker with a `--urls` path that does not exist. At each site,
    beside the existing `write_json`, `<dispatch dir>/<file stem>.urls` is written — **one
    URL per line, no JSON** — from the `to` field of the
    `<run-dir>/pointers/<source>.jsonl` lines the workers wrote for the naming rows, from
    `points-at` for `code-github`, and from the `url` field of the probe's own pointer list,
    whose shape is `{"url", "from-post", "why"}` and not the workers' three keys. Lines are deduplicated by
    `canon.key` and keep first-seen order, so the assertion "exactly the URLs that row was
    owed" is decidable by set against what the earlier rows recorded. The jev branch passes
    that path as `--urls`; `.pointers.json` stays untouched for any row still on a grok
    bind, which is what makes this an addition rather than a replacement.

## jevterms.py: the wave 0 to wave 1 lift

  - `jevterms.py --wave0 <waves/00 dir> --question <text> --base <the wave-01 base query
    file `runhelp.py write-queries --wave 01` just wrote> --out <file>` — the lift, and the one place G13's boundary is enforced in code.
    **The input is named, not "the returned text".** `jevterms.py` reads exactly two
    things under `--wave0`, and nothing else in that directory:
      1. `<wave0>/new.json` → for each document, the three string fields `title`, `url`
         and `why`, concatenated with newlines. `why` is wave 00's own prose and is read
         **only here**, as a character source; G13 bars it from becoming a record value,
         not from being cut up.
      2. `<wave0>/dispatch/web-chatgpt.json` → `payload.docs[*].title`, `.url`, `.why`,
         the same three fields, for the documents that did not survive into `new.json`.
    A missing or unreadable file is skipped silently and the other still counts; both
    missing means zero terms, which is G16's `wave0-absent` mode, not an error.
    Candidate terms are cut out of that text **by regex, never generated**:
    four extractors, each a literal pattern, applied to that text with `re.findall` and
    deduplicated case-insensitively:
    ```python
    VERSION = r'[A-Za-z][\w.-]*\s*v?\d+(?:\.\d+)+'
    REPO    = r'(?:gh:|github\.com/)([\w.-]+/[\w.-]+)'
    QUOTED  = r'[“"\u300c]([^”"\u300d\n]{2,40})[”"\u300d]'
    CAPRUN  = r'\b(?:[A-Z][\w.-]+)(?:[ -](?:[A-Z][\w.-]+)){1,3}\b'
    ```
    A term shorter than 3 characters, longer than 60, or already a token of `--question`
    (casefolded) is dropped before jev sees it. jev is then
    asked one typed question per candidate — is this term an entity of the question,
    Choice `yes|no|unclear` — and only `yes` at or above the cookbook's 0.8 confidence
    gate survives. Code assembles the output: for each surviving term `t` and each item
    in `--base`'s `shared`, one new item `{"text": f"{item['text']} {t}", "lang":
    item["lang"]}`. **The output's `shared` is `--base`'s items first, unchanged, then the
    new ones**, capped at three times the base length. Additive by construction (G16):
    wave 1 can only gain queries, never lose one, so a wrong term cannot cost recall. No
    string jev produced reaches the file: a term is a page span and the sentence around it
    is discarded.
    The written file must satisfy `cmd_queries` exactly (`run.py:1126-1142`, read
    2026-09-23), and its three rejections are why this is spelled out rather than left to
    the executor:
    ```json
    {"wave": 1, "shared": [{"text": "...", "lang": "en"}], "per-class": {}, "focus": ""}
    ```
    `wave` must equal the `--wave` argument or `queries` dies `QUERIES-WAVE`; `shared`,
    `per-class` and `focus` must all three be present or it dies `QUERIES-SHAPE`; and
    `site`, `probe-sites` and `since` must all be **absent** — `run.py` fills them itself
    from the previous wave's `next.json` and from `question.json`, and their presence dies
    `SITE-FROM-NEXT` / `SINCE-FROM-QUESTION`. `--base` is **not** wave 00's
    `queries.json`: that file does carry all three (`run.py:1106-1116`) and is never passed
    here — jevterms reaches wave 00 only through `--wave0`, and only for its documents.
    `--base` is the wave-01 file `runhelp.py write-queries --wave 01` wrote, whose shape
    (Phase 7, `runhelp.py`) already omits `site`, `probe-sites` and `since` by
    construction. The lift copies its `shared` through unchanged, copies `per-class`, and
    carries `focus` unchanged, so the three rejections above cannot fire on a file this
    pipeline produced, and the executor has one file to pass, not two.

## run.py: wave order, the two changed lines

  - `run.py`: wave order. Exactly **two lines** change, and both are about wave 0.
    First, the row filter. `cmd_wave` today reads (`run.py:1272-1273`, verified
    2026-09-24):
    ```python
    if wave_n == 0:
        wanted = {"shelf"}
    ```
    which would skip `web-chatgpt` with `skip-reason: wave-0-shelf-only` and leave G16
    without its lead generator. It becomes:
    ```python
    if wave_n == 0:
        wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}
    ```
    The `or {"shelf"}` is what keeps a pre-plan table runnable: `sources.legacy.json`
    carries no `wave` field on any row, the set comes out empty, and a run made against it
    does wave 0 exactly as it does today — unchanged by construction rather than by a flag.
    Second, the wave-0 chase suppression. `chase_prep`'s loop head is `for row in
    to_dispatch:` (`run.py:1397`, verified 2026-09-24), and the row is skipped only for a
    missing `chase` or an `effective_bind` of `local`. Today wave 0 carries only `shelf`,
    which is `bind: local`, so nothing chases; `web-chatgpt` is `bind: chatgpt` with
    `chase: web-chase` and `pointer-only: true`, so it would. Its first statement becomes:
    ```python
    for row in to_dispatch:
        if wave_n == 0:
            continue
        sid = row["id"]
    ```
    G16 says why, and says it without the pre-chase snapshot this sentence used to claim:
    `cmd_wave` writes `new.json` at `run.py:1673`, **after** the chase merge at 1485-1556,
    so there is no earlier copy of it to read and the executor must not go looking for one
    — no snapshot of `candidates` inside `cmd_wave`, which the paragraph below forbids
    along with every other change to this function. The `continue` is what keeps the chase
    out of the file `jevterms.py` reads, and those chased documents would land in a
    `new.json` G13 never adopts.
    Nothing else in `cmd_wave` is touched. In particular the `wave: 1` rows keep being
    selected by `wanted_active_ids(question)` and the four partners keep being `continue`d
    before `to_dispatch` (`run.py:1283-1284`) and chased inside the same call from
    `chase_prep` / `_run_chase_jobs` (`run.py:1467-1490`); there is no third `run.py wave`
    and no wave-2 dispatch to write.
    The rest of the order is the existing commands: `new` writes wave 00's `queries.json`
    (`run.py:1106-1116`); when wave 00 has its `new.json`, `next_wave_to_run`
    (`run.py:1045-1052`) advances; `jevterms.py` runs on wave 00's directory; and its
    output is handed to `run.py queries --wave 1`, which already refuses a wave below 1
    (`run.py:1126-1127`) and already writes each row's `<disp_dir>/<sid>.queries.json`
    (`run.py:1314-1316`).
    `test_wiring.py` asserts the substituted line both ways: with a table whose rows carry
    `wave: 0`, `cmd_wave`'s wave-0 `wanted` is `{"shelf", "web-chatgpt"}`; with
    `sources.legacy.json` it is `{"shelf"}`.

## dispatch.py: four edits, not one

  - `dispatch.py`: **four edits, not one.** The argv branch is the visible one; two more
    are in the six lines after it, and without them a `jev` worker launches with an
    environment this plan's whole constraint argument says it must not have. The fourth is
    the run id, which this process does not hold at all.
      1. `BIND_TOOLS["jev"] = "jev_browser"`, and a new branch in the bind→runtime chain
         (713-756) that, for `bind == "jev"`, shells `jevworker.py` instead of building a
         `grok_argv`.
      2. **The environment at `dispatch.py:766`.** Today that line is an unconditional
         `env = worker_env()` — `dispatch.py`'s own, not `jevenv`'s — and
         `dispatch.worker_env` (`dispatch.py:193-204`) ends with: when neither `GH_TOKEN`
         nor `GITHUB_TOKEN` is set, call `gh_token()`, which runs
         `subprocess.run([gh, "auth", "token"])` (`dispatch.py:174-190`) and puts the
         result in the worker's `GH_TOKEN`. That is **the gh CLI, which the constraint
         names among the things this run may not use**, executed before every worker
         launch, and it is invisible to `no_foreign_api` because nothing writes it to
         `api-calls.jsonl`. It also hands the worker a credential G3's fence exists to
         strip. The line becomes:
         ```python
         env = (jevenv.worker_env()
                if bind == "jev" else worker_env())
         ```
         so for a `jev` row `gh auth token` is never reached — the call is not logged
         better, it does not happen.
      3. **The HOME at `dispatch.py:767-768`.** `env["HOME"] = isolated_home(...)` points
         the worker at a temp directory holding one `.grok` symlink and nothing else
         (`dispatch.py:165-171`). A grok worker wants that; a jev worker cannot survive it,
         because Playwright's browser cache and `jev`'s own configuration both live in the
         real home, and a worker pointed at an empty temp home re-downloads a browser it was
         told not to download (`JEV_BROWSER_SKIP_BROWSER_DOWNLOAD` in `PIN_ENV`) and then
         fails at launch. Both lines are therefore skipped for `bind == "jev"`, which keeps
         the real `HOME`.
      4. **`--run <id>` on the parser, and the matching parameter on `run_dispatch`.**
         `dispatch.py` holds no run id today: its parser declares eleven options and none is
         a run (`dispatch.py:982-992`), and `run_dispatch` passes none (`run.py:562-601`,
         both read 2026-09-30). Every flag in the argv below that names a run rests on this
         edit. The id is **carried, never sliced out of `--out` or `--cwd`** — a run is
         named, not derived from a path — and one parameter reaches the ordinary, chase and
         probe paths because each goes through `run_dispatch` (`run.py:1167`, `:1220`,
         `:1577`). All four call sites pass the nine required arguments **positionally**, and
         one test mirrors that list: `test_chase_dispatches_run_concurrently`
         (`test_run.py:2412-2439`) monkeypatches `run_dispatch` with a stand-in that
         re-declares all ten parameters and forwards them positionally, so it gains the new
         parameter in the same edit or the wave dies of `TypeError` inside a thread.
         `test_intake.py:361` is an `assertIn` over `run.py`'s source text and needs nothing.
    `test_wiring.py` asserts the first three: with a `bind: jev` row it monkeypatches
    `dispatch.gh_token` to raise and requires the dispatch to succeed anyway, requires the
    built env to carry **no `GH_TOKEN` and no `GITHUB_TOKEN` and none of
    `jevenv.STRIP_KEYS`**, and requires `env["HOME"]` to equal the real home. It is
    `STRIP_KEYS`, **not** `KEY_NAMES`: `worker_env()` resolves the jev key and exports it
    under *every* name in `KEY_NAMES` (Phase 1's contract), so a test demanding the env
    carry none of `KEY_NAMES` would reject the only environment a jev worker can run in.
    The same test therefore asserts the other direction too — the jev key **is** present
    under every `KEY_NAMES` entry — so neither half can be satisfied by handing the worker
    an empty environment. The first of those is the one that matters: a
    test that only inspected the env would pass against an implementation that still ran
    `gh auth token` and then discarded its output. The argv is written out here, in the two forms it takes:
    ```
    # an active row: the query form
    python3 <skill>/scripts/jevworker.py
      --row              <row id>
      --run              <run id>                              # edit 4 above
      --queries          <dispatch dir>/<row id>.queries.json   # already written by run.py
      --facets           <shelf>/runs/<run id>/facets.json
      --question-file    <shelf>/runs/<run id>/question.json
      --deadline-seconds <the effective timeout, minus 240>
      --out              <a mktemp file dispatch then reads as the payload>

    # a partner row on a chase job, and code-github: the URL-list form
    python3 <skill>/scripts/jevworker.py
      --row <partner row id> --run ... --facets ... --question-file ...
      --deadline-seconds ... --out ...
      --urls <dispatch dir>/<file stem>.urls    # written by chase_prep, one URL per line
    ```
    Both forms are Phase 4's, verbatim, and three things an earlier draft of this section
    had are gone: `--source` (the flag is `--row`), `--question` with the question text
    inline (it is `--question-file`, because G24 gives the worker offsets and the text comes
    from the shelf run's `question.json`), and `--since` (a `run.py new` option; the window
    is applied to `new.json`, never by the worker). There is no `--run-dir`: every path the
    worker needs is passed whole. There is no `--wave` either — no worker output is
    wave-keyed, the material root is `<run-id>/<source>/<slug>/` and the pointers file is
    `<run-dir>/pointers/<source>.jsonl`, and `run_dispatch` holds a wave no more than it
    held a run, so the flag rested on a value nothing supplies and no consumer reads.
    **`--queries` and `--urls` are alternatives, and exactly one is required.** A
    partner is never in `to_dispatch`, so `run.py` writes no `<partner>.queries.json` and
    there is no file to pass; a partner is given a URL list instead, which is what
    Phase 4 step 7 consumes. The list is `chase_prep`'s, built from the
    `<run-dir>/pointers/<source>.jsonl` lines the workers wrote — one object per line,
    `{"from", "to", "row"}` — and for `code-github` from the repository URLs other rows
    emitted. **Unlike `--queries`, that file does not exist yet**: it is the ninth `run.py`
    edit above, written by `chase_prep` beside the `.pointers.json` it already writes, and
    named from the same `file_stem` the job's own `brief`, `out` and `cwd` paths are named
    from (`run.py:1472-1482`). `dispatch.py` derives that path from the stem like the others
    and receives no URL list itself, because the chase job carries none.
    `jevworker.py` exits 2 `QUERIES-OR-URLS` when both flags are given or neither is.
    `--queries` needs no new code and no import. `run.py:1314-1316` already writes
    `<dispatch dir>/<source id>.queries.json` as `{"queries": [{"text", "lang"}, ...]}` —
    the output of `source_queries(plan, sid)` after `apply_site_prefix` — and that file is
    exactly the shape `jevworker.run` iterates. The jev branch passes **that existing
    path** as `--queries`. `dispatch.py` must not import `source_queries` from `run.py`:
    `run.py:52` imports `dispatch` at module load, so the reverse import is circular and
    would break every `run.py` command. It must not pair strings with a language either —
    `run.py:1106-1116` already writes `shared` as `{text, lang}` objects. `--urls`
    is passed only for a `partner` row and for `code-github`, and the write lands before
    `_run_chase_jobs` is called (`run.py:1472-1484`), in the same place the existing
    `write_json(ppath, pointers)` sits — so the file is on disk before any chase job is
    built, and the chase job itself still carries no URL list. That file is how a partner
    reaches Phase 4 step 7 with URLs instead of a query. The branch reads `effective_bind()`
    (446-450) like every other, so a row pinned to grok by `--bind` still reaches grok.

## Stubbing the jev rows, and why the partners are left alone

Phase 7's alternative for "the `bind: jev` rows must ship before `jevworker.py` is ready" stubs
every **active** `bind: jev` row and leaves every **partner** one untouched. That asymmetry is
measured, not an omission.

`chase_prep` walks `to_dispatch` and reads the **naming** row's `chase` field
(`run.py:1397-1402`, read 2026-09-24), never the partner's own `status`. So setting a partner to
`stub` would not stop a single chase: the chase fires because an active row names it. Detaching
the link instead — clearing the naming row's `chase` — is barred as well, because
`test_sources.py:63-64` asserts every `active` row carries a truthy `chase`.

Nothing therefore needs doing to the partners, and nothing breaks. A chase that cannot run is
recorded rather than fatal: `run_dispatch` calls `subprocess.run(cmd, check=False, …)` and
returns `{"ok": False, "hole": "dispatch wrote no output for <id>", …}` (`run.py:603-618`).

Stubbing the **actives** is still worth doing even though the same hole would be recorded for
them: it turns a row that would have produced a hole into a row the run skipped **on purpose**,
with a dated `skip-reason` a later reader can act on.

## gate.py: the four checks

  - `gate.py`:
    - `no_foreign_api` — BLOCK when `<run>/api-calls.jsonl` names a binary outside
      `{jev-browser, jev, git}` — three names, not four: `jevctl` is a package whose
      executable is `jev`, so a fourth entry spelled that way could never match a logged
      `binary` — or is missing for a run with any `bind: jev` row.
      This is G1 made mechanical, and its limit is stated rather than glossed: the check
      reads a log, so it can only see calls something wrote to the log. It establishes
      done_criteria (3) **together with** two things that close the gap at the source
      rather than after it — `jevenv.worker_env()`, which strips the keys so a foreign call
      has nothing to authenticate with (G3), and the `dispatch.py` edits above, which
      remove the one call this plan found that was both forbidden and unlogged
      (`gh auth token`, `dispatch.py:174-190`, reached from the `worker_env()` at 766 on
      every worker launch). `test_wiring.py` asserts that call is not made for a `bind:
      jev` row by making `gh_token` raise. A check that read only the log would have
      reported zero foreign calls on a run that made one before every worker, which is
      exactly what this run would have done.
    - `wave0_unadopted` — G13 made mechanical. BLOCK when any row `rows_for_run`
      (`gate.py:117-126`) returns for this run carries `wave == 0`. `cmd_adopt` writes an
      integer `wave` onto every row it adopts, and a census of the live shelf on
      2026-09-24 found 734 rows at wave 1, 201 at 2, 102 at 3, 35 at 4, 13 at 5, 9 at 6,
      304 at `null` (rows adopted before the field existed) and **none at 0** — so the
      check starts from a shelf it already passes, and any 0 it ever sees is this plan's
      own regression. It is needed because `needs-chase` does not close the hole:
      `cmd_adopt` filters on `grade in AB` and never reads that key (verified 2026-09-24),
      so a grade-B wave-00 document is adoptable and only *not calling adopt on wave 00*
      keeps it out. `null` is not 0 and never BLOCKs, so every legacy row and every
      historical run in the shelf pass untouched.
    - `main_unread` — three clauses, each reading a file that actually exists. There is
      no transcript of main's own reads anywhere in this skill, so the check is
      structural: it asks whether the artefacts main wrote could have been written without
      opening a body.
      1. **Shape**: two arms, scoped differently on purpose. BLOCK when **any** doc in
         `waves/*/new.json` carries a `body` or `text` key holding content rather than a
         path — every doc, whatever produced it, because a body sitting on a wave doc is a
         read however it arrived. The second arm, `why` longer than 200 characters, fires
         only on docs carrying a `jev` key, by the same `SKIP non-jev` rule stated under
         `sources_fetchable` below: the 200-character ceiling is Phase 3's `compose_why`
         and no legacy worker was ever held to it. Measured on the live shelf 2026-09-24,
         `web-chatgpt` documents carry `why` of 336 to 1030 characters and wave 00's own
         documents in `r-20260909-agent-memory-staleness` reach 506, so an unscoped arm
         would BLOCK every wave 00 G16 dispatches and every historical run in the shelf —
         a run would fail on material main never touched.
         `why` lives on the wave's `new.json` docs, not on the adopted shelf row, which
         carries `claim` — the check reads each at the file that holds it.
      2. **Provenance**: BLOCK when an adopted row's `claim` is not byte-identical to the
         `claim` on its `new.json` doc. Main cannot improve a claim without reading the
         page, so a claim that changed between the wave and the shelf is a read.
      3. **Leakage**: BLOCK when `waves/*/explain.md` or `waves/*/study.*.md` contains
         the material root path, or when **prose main wrote** contains a run of 200 or
         more characters that appears verbatim in any `<material>/**/*.md` of that run.
         "Prose main wrote" excludes exactly one thing: `explain.md`'s `claim:` lines,
         which `rank` fills from the doc's own `claim` span — an unabbreviated span **is**
         a verbatim run of the body, so scanning them would BLOCK every run that followed
         the skill. `study.*.md` is scanned **in full**: `write_study` (`run.py:875`)
         leaves `{{shipped}}`, `{{numbers}}` and `{{proposal}}` for main to fill and never
         copies a claim span, so every character in it is main's own.
      Clause 3 is the one that catches a real read, and it is checkable because Phase 4
      persisted the bodies to compare against.
    - `sources_fetchable` — replaces `http_status()` at line 262, which does a `HEAD` then
      a `GET` through `urllib.request` on every adopted URL and is forbidden outright by
      G1. The replacement reads the wave record, not the shelf row: `cmd_adopt`
      (`run.py:2299-2321`) copies `claim` and `master` onto the row and **not**
      `material` or `jev`, so the visit path exists only on the wave doc. The join is
      stated here because the row carries no document key either — its `id` is
      `next_row_id`'s `<run>-<class>-<nnn>`, which matches nothing in `new.json`. For each
      row `rows_for_run` returns (`gate.py:117-126`), the check takes the row's
      `source-urls`, canon-keys each with `canon.key`, and selects the wave docs whose own
      `canon.key(url)` is in that set; those are the adopted docs, and their
      `material.visit` is what it opens. A doc the join does not select is not adopted and
      is not read — which is why an un-adopted grade C failure never BLOCKs. It BLOCKs
      when a selected visit **failed** — `status` in `{"error", "stuck", "timeout"}`, or
      `final_url` absent. It tests the failure set rather than asserting a success
      spelling, because the success word is jev-browser's to choose. Liveness is
      established by the browser that actually read the page, not by a second fetch.
      A doc carrying no `jev` key was not produced by a jev worker — every pre-plan row, and
      every document of every historical run in the shelf — and for those the check reports
      `SKIP non-jev` and does not fetch. The same rule governs `main_unread`'s clause 1
      `why` arm and its clauses 2 and 3. Without it no historical run could ever `GATE PASS`
      again, and these checks are registered globally: `gate.py all` runs them on whatever
      run it is given. The criterion is which worker produced the doc, not when it was
      adopted.

## SKILL.md: the sentences that change

  - `SKILL.md`: step 3 (line 110) currently reads "`rank` fills `new.json` ranks, updates
    `ranking.json`, and writes `explain.md` from `templates/explain.md`; fill each
    `claim:` line and the commentary." Writing a claim is exactly what main can only do by
    reading the page, so that clause is replaced: `rank` fills each `claim:` line from the
    doc's own `claim` (Phase 3's span), and main writes only the commentary and the
    study guide's placeholders from the ranked survivors, **never opening a material
    path**. The source-table section documents `bind: jev` with **all seven** row fields Phase 2
    adds, named: `query-url`, `query-url-alt`, `jev-task`, `jev-task-doc`, `candidates`,
    `record` and `wave` — every one of them required on an `active` row. Seven and not six:
    an earlier draft of this line counted the fields before `query-url-alt` was added, and
    a skill section documenting six of seven leaves the newest one undocumented in the file
    a future executor reads instead of this plan. It is also not nine: a draft between the
    two added `storage-state` and `headed` for `community-x`, and G17 and G20 took both
    names out of the vocabulary before this phase ever wrote them down.
    Without this edit the skill's own instructions still ask main to do what G6 forbids,
    and `main_unread` would BLOCK a run that followed them.
    Two further SKILL.md clauses are wave-0 claims the Phase 7 `run.py` change falsifies,
    and both mislead an executor who reads the skill rather than this plan:
      - step 2 (line 109 — **not** 110, which is step 3, the `claim:`-line edit above;
        line 110 also contains the phrase "wave 00 is the shelf-only wave", so an executor
        sent to the wrong line edits the rank paragraph) reads "Wave 00 dispatches shelf
        only; wave 01 dispatches every
        active source…". It becomes "Wave 00 dispatches the `wave: 0` rows — `shelf` and
        `web-chatgpt` — and never chases; wave 01 dispatches every active source…".
      - step 5 (line 112) reads "After Q&A, if the wave had new documents, `run.py adopt
        --wave NN`." It becomes "After Q&A, if the wave had new documents, `run.py adopt
        --wave NN` — **never on wave 00**, whose documents are leads, not findings
        (G13); `gate.py`'s `wave0_unadopted` BLOCKs a run that adopts one anyway."
    Without the second edit an executor following the skill calls `adopt --wave 00`, which
    G13 names as the whole fence, and the gate check then BLOCKs a run that was correct
    everywhere else.

## runhelp.py: write-order, write-queries and write-study

  - `runhelp.py write-order --shelf <shelf> --run <id> --wave <nn> --out <file>` — the order
    file `run.py rank --order` requires, a JSON array of document keys (`SKILL.md` step 3).
    It is written in code, not chosen by main, so every run this plan makes is ranked by the
    same rule: grade `A` then `B` then `C`, then `published` descending with undated last,
    then the canon key. A total order, so two runs differ in what they found and never in
    how they were sorted. **A document carrying `merged-into` is omitted from the order
    file**, which is the one place the merge takes effect on what main receives.
  - `runhelp.py write-queries --shelf <shelf> --run <id> --wave <nn> --out <file>` — a
    wave's query file in the shape `run.py queries` validates: `{"wave": <nn>, "shared":
    [{"text": <query string>, "lang": <the run's language>}, …], "per-class": {}, "focus":
    ""}`, with no `site` and no `since` key (`run.py:1135-1142` rejects both). `shared` holds
    **objects, not strings**, and `focus` is `""` — both copied from what `run.py new` writes
    for wave 00 (`run.py:1106-1116`), because `source_queries` (`run.py:622-637`) keeps only
    dicts with a `text` key and silently drops the rest: a list of bare strings would
    dispatch every row with an empty query list and no error.

### write-study

`runhelp.py write-study --shelf <shelf> --run <id> --wave <nn>` fills the skeleton
`rank` already wrote (`run.py:882-897` renders `templates/study.md` and leaves the
placeholders for the planner). It is in this plan because `study_present` is a **registered
gate check** — `gate.py:52` and `:839`, `check_study_present` at `:732` — and it is
machine-checkable only before qa: `_note` routes every complaint into `decisions` rather than
`bad` once `qa.md` exists (`gate.py:748-753`). A run that calls `qa` straight after `rank`
therefore reports an unfilled guide as a non-blocking decision, which is what the first draft
of `checks/phase7.sh` and `checks/phase8.sh` did, and both phases passed without the work the
SKILL.md edit requires.

**Half the template is already filled when `write-study` runs**, and getting that division wrong
was two drafts of this section. `run.py`'s own `write_study` substitutes `{{wave}}`, `{{n}}`,
`{{question}}`, `{{sources}}` and `{{sns_items}}` once, and `{{project}}`, `{{count}}`,
`{{grades}}` and `{{keys}}` per cluster, emitting one `## 節 <k>:` block per
`cluster_study_projects` group (`run.py:901-944`, read 2026-09-28). `{{sources}}` there is
`csv_join(dispatched_source_ids(wp))` — the ids this wave **dispatched**, not the sources its
documents happened to come from — and `{{n}}` is `len(docs)` after `gate.study_docs`.
`runhelp.py write-study` fills the **ten that are left**, and nothing else. Nine of them are
placeholders `templates/study.md` still carries after that pass; the tenth, `{{disposition}}`, is
not in the template at all — `run.py` **writes** it as a literal into each SNS line (`:930-932`)
and leaves it standing, so a guide is unfilled until it is replaced too.

- `{{shipped}}` — the group's `master.shipped` spans, deduplicated by `canon.key`; the empty
  string when no member has one.
- `{{numbers}}` — the digit-bearing fragments of each member's `claim`, `、`-joined, in the
  members' `rank` order. **A fragment is defined mechanically**, because "the numbers in the
  claim" is not: split each `claim` on `、`, `。` and newlines, strip each piece's surrounding
  whitespace, and keep the pieces that contain a character in `[0-9０-９]`. Nothing is
  reformatted, no number is lifted out of its piece and no piece is split further — so every
  fragment is a **substring of that document's own `claim`** by construction, which is the one
  property `checks/phase7.sh` and `checks/phase8.sh` can assert an arbitrary constant out of. The
  empty string when no member's claim carries a digit. `claim` is the span Phase 3 typed and
  capped, never a re-reading.
- `{{proposal}}` — exactly one of three words, no qualifier, so the same check can read it, and
  the three are a **precedence** rather than three independent tests, because a group can satisfy
  two of them at once: `保留` first, when any member carries a `merge-evidence` row scored
  `unclear` — an unclear merge means the group's identity is in doubt, and a recommendation made
  over a doubtful identity is the recommendation that has to be withdrawn; then `採る` when the
  group holds a grade A or B document; otherwise `落とす`, which is reached only when every member
  is C and no merge is unclear.
- `{{criteria}}` — one line, a format string: `<question.json's question> に数字か一次資料で
  答えている文書を採る`. Not the grade legend, which the template already carries on its own line.
- `{{disposition}}` — one per `{{sns_items}}` line, `run.py:930-932` having written the line and
  left this word. The SKILL sentence is 「落とすのは link だけの転載に限る」, so **`残す` is the
  default and `落とす` is the narrow case**: `落とす` when the document's `claim` is empty, or when
  its stripped `claim` is a substring of its own `title` — a repost that says nothing its own
  headline did not. `残す` otherwise. An earlier draft had this inverted, keeping only a
  digit-bearing or grade-A/B claim and dropping everything else, which drops a substantive
  non-numeric grade-C post and is the opposite of what the sentence says: 限る names an exception,
  not a threshold.
- `{{off_axis}}` — **the empty string, every time**, and this is measured rather than chosen:
  `cluster_study_projects` gives every document a group id, falling back to the document's own
  `key` when it names no project (`run.py:842`, `study_project_id` at `:825-829`), and
  `write_study` emits one `## 節` block per group. So the set of documents 主軸外 could hold —
  documents in no `## 節` block — is empty for every wave, and an earlier draft of this line
  ("the live documents in no cluster, one `- <title> — <url>` line each") described a branch that
  cannot be reached. The placeholder is still **filled**, with the empty string, because the
  guide checks fail on any remaining `{{`. A wave whose 主軸外 should say something is a change to
  `cluster_study_projects`, not to this helper.
- `{{q1}}` — **one** question, and its text is a format string, not a judgement:
  `<question.json's question> ── <the rank-1 document's project id> は採るべきか(grade
  <that group's grades>、<that group's count> 件)`. **No `Q1: ` prefix**: `templates/study.md:28`
  is already `Q1: {{q1}}`, so a value carrying the label renders `Q1: Q1: …` and the guide check
  (`^Q1: *\S`) passes it. `{{q2}}`..`{{q4}}` are filled with the empty string.
  `_study_filled_questions` must return between 1 and `STUDY_MAX_QUESTIONS` (`gate.py:699-713`,
  range test at `:768`), so zero is a BLOCK and a second question buys nothing the check measures.

**Live** means, once, for every bullet above: in the wave's own `new.json`, not carrying
`merged-into`, and not word-only by `gate.study_docs` (`gate.py:679-683`) — the same filter
`check_study_present` skips a wave by (`gate.py:696`, `:741`), so the two cannot disagree about
which documents owe a guide. Edit 7 is what makes the first clause true of `write_study` as well:
`ranked_docs` is built from `live`, and `write_study` is called with it (`run.py:1780`, `:1791`).
The order is each document's `rank`, which `run.py rank` writes into
`new.json` (`run.py:1742-1747`); the run-level `ranking.json` (`run.py:1748-1779`) is not read,
its `entries` being the shelf's cross-wave ledger rather than this wave's order.

**Which group a document is in is `run.py`'s decision, not this helper's**, and the helper must
reproduce it exactly or its per-節 values describe the wrong members: `study_project_id`
(`run.py:825-829`) is `canon.project_key(doc["same-project"])` when `same-project` is a non-empty
string and `canon.project_key(doc["key"])` otherwise, and `cluster_study_projects`
(`run.py:832-847`) groups by that id in first-appearance order over documents sorted by `rank`
then `key`. So `key` and `same-project` are inputs of `write-study` as much as `claim` is, and
"grouped by `canon.project_key`" — which an earlier draft of this section and of the plan both
said — is the rule for only the documents that name no project.

Every value above is a span or a field of a document Phase 3 or Phase 4 already produced, so
`write-study` opens **no material path** (G6) — which is what the edited SKILL.md sentence means
by "main writes only the commentary and the study guide's placeholders from the ranked survivors,
never opening a material path".

`test_wiring.py` asserts `gate.py check study_present` returns `PASS` on a `tmp_path` wave
after `write-study` and `BLOCK` on the same wave before it — the pair, because a `write-study`
that wrote nothing and a `study_present` that never blocks are indistinguishable from one
assertion. It also asserts the **mapping** of the ten, on a two-document fixture: `{{proposal}}`
renders 採る for a fixture holding a grade B document, 落とす when both are C, and **保留 for a
fixture that is both** — a grade B document and an `unclear` merge row, which is the precedence
above and the one case three independent tests would get wrong; `{{numbers}}`
renders only fragments that are substrings of the fixture's own `claim`s, `{{shipped}}` only urls
present in a fixture `master.shipped`, `{{disposition}}` 落とす for the bare repost whose `claim`
sits inside its own `title` and **残す for a substantive grade-C claim carrying no digit**,
`{{criteria}}` the format string above carrying the fixture's own question verbatim (an
arbitrary sentence there passes every other check in the suite), `{{off_axis}}` the empty string
**on a fixture whose two documents name no `same-project` and therefore cluster separately** —
which is the unconditional rule above, not the accident of their clustering together —
`{{q2}}`..`{{q4}}` empty, `{{q1}}` the format string above with the fixture's own question and
project id and **no `Q1: ` prefix**, and the cluster membership itself: a fixture whose two
documents share a `same-project` string yields one group, and the same two with **distinct
`canon.project_key(key)` values** and no `same-project` yield two. Distinct `key`s are not
enough for that second fixture: `project_key` reduces `gh:owner/repo/a` and `gh:owner/repo/b`
to the same `gh:owner/repo` (`canon.py:275-290`), so two documents from one repository cluster
together however their keys differ. Without this,
filling every placeholder with an arbitrary constant satisfies `study_present` and the
no-`{{`-left check both, and nothing decides that the guide is about this wave.

The live assertions those two scripts make on a real guide are exercised the same way, and on
fixtures rather than on a run — **and each script runs its own suite before the assertions it
guards**, `checks/phase7.sh` and `checks/phase8.sh` both calling
`study-fixtures/run.py` immediately before `runhelp.py write-study`, because a suite no command
runs is a suite a regression walks past: `checks/study-fixtures/run.py` extracts the `STUDY`
heredoc from
`checks/phase7.sh` and `checks/phase8.sh`, **asserts the two copies are identical except for
their `TAG` line** — they are the same contract asserted in two phases, and a fix applied to one
of them only is the failure that guards against — and runs it over one faithful guide and eight
that each break one requirement (an arbitrary 数字 constant, a qualified 案, an empty `Q1`, a
doubled `Q1: ` label, a surviving `{{criteria}}`, a dropped key, an invented `何を出したか` url,
and no `planner 案:` line at all). It prints `STUDY-FIXTURES-OK 9`.
