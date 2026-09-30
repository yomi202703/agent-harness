# Phase 3: the seven typed judgement calls

This file holds Phase 3's `Produces` block from `_dev/plan/exsource-jev.md`, lifted out
unchanged: each typed call's signature, its dataclass fields and the reasoning behind each
one. The phase names the seven calls and their return types; the derivations live here,
because a phase carrying them sits at grill-plan's 200-line cap (SKILL.md, "Task
right-sizing"). `jevjudge.py` is the module; `checks/judge-fixtures/contract.json` admits the
fixtures every one of these is tested against.

## The seven, in full

All seven live in `jevjudge.py` and each returns a dataclass. **Every one ends with the same
two parameters, `log_dir: Path` and `budget: Budget`**, written out on each signature below
as `…, log_dir, budget`. `log_dir` because each call logs itself through `log_call`, which
takes it and reads no ambient path, and `budget` because each starts a subprocess with `budget.cap(120)`. Neither
is constructed here — a budget built inside the helper would start its clock at the wrong
instant, and a log path derived here would guess the run. When `cap` returns `None` the entry
point raises Phase 1's `BudgetExhausted` rather than returning a half-filled dataclass, which
is what makes the caller's rule a single rule (**d-ah-20260930-172640**):
  - `facets(question: str, spans: list[list[int]], body: str, log_dir, budget) -> Facets` with
    `matched: list[int]` — the indices of the facets this body satisfies — and
    `confidence: list[float]`, one entry per facet in `spans` order. **One typed `jev` call
    per facet**, its text `question[start:end]` sliced by code, answered `yes|no|unclear`;
    only `yes` at or above 0.8 enters `matched` (G24). One body costs `len(spans)` typed
    calls, the largest multiplier in this plan, so **`facets` checks `cap` before each of them
    and not once for the loop**, raises on the first refusal having asked `k` of `len(spans)`,
    and **returns no partial `Facets`** (**d-ah-20260930-172640**). The caller asserts each span is
    in range and that `spans` is ordered and disjoint, and raises otherwise — the offsets are
    the only thing standing between main's boundaries and the owner's words.
  - `primacy(url: str, body: str, log_dir, budget) -> Primacy` with
    `choice: Literal["primary","secondary","self_primary"]`, `confidence: float`, and
    `points_at: list[str]` — the URLs the body offers as the thing it is *about*, empty
    for `primary`. **On the doc this field is the key `points-at`**, the hyphen form every
    other phase and `DOC_KEYS` use; the underscore is only the Python attribute, an
    identifier holding no hyphen. `self_primary` is the case Phase 5 owns: an aggregator
    the claimant publishes through, so it is the claimant's own venue even though the
    domain is not theirs (a Hugging Face model card, an arXiv abstract, a GitHub release).
    **A candidate URL is right-stripped of a backtick as well as of `.,;。`** before it is
    offered as a choice or stored: the markdown export wraps an inline-code URL in backticks,
    and without the strip the same URL enters `points_at` twice, once malformed — measured
    2026-10-01 on the `chinese-csdn` fixture, where three of nine pointers ended in one.
  - `dates(body: str, log_dir, budget) -> Dates` with `published` and `updated`, each `str | None`,
    each an ISO date **sliced from the page**, never inferred from a relative phrase.
  - `same_artefact(a: str, b: str, log_dir, budget) -> Same` with
    `choice: Literal["same","different","cannot_tell"]` and `confidence: float`, given two
    bodies. This is the one question code cannot answer and it is what Phase 6's `jev` fold
    calls; it lives here with the other typed calls so it is tested against fixtures rather
    than against a live run. **The pair shares the one 16000-character state cap and each
    side's slice ends at a sentence boundary**, by the rule the span calls use: a slice taken
    mid-sentence makes every long page a truncated fragment, and `cannot_tell` then reports
    this function's own cut rather than the pages. **Each side is bounded at half of what the cap
    leaves once the two `PAGE A` / `PAGE B` labels are paid for — 7992 characters, not 8000 —
    and whatever one side leaves unused passes to the other**: two long bodies get 7992 each,
    a shorter one is taken whole, and the rule is therefore total — three of the eight fixtures are longer than the whole cap
    (**d-ah-20261001-005554**).
  - `claim_span(question: str, body: str, log_dir, budget) -> Span` with `start: int`, `end: int` and
    `text: str`, where `text == body[start:end]` byte-for-byte. The caller asserts that
    equality and raises on mismatch, which is G13 enforced rather than trusted. **Both span
    calls offer sentence-scale candidates, never line-scale**, and a returned span ends at a
    sentence terminator or at the body's end, because `jev-browser`'s markdown export puts a
    whole page body on one line and a newline split offers the page itself, which the identity
    assertion passes unchanged (**d-ah-20260930-234851**).
  - `shipped_span(body: str, log_dir, budget) -> Span | None` — the same shape, for the same
    reason: `master.shipped` is one of the three strings G13 names, so jev chooses the span
    and code slices it. `None` when the body names no artefact, which is the common case and
    is why Phase 4 writes `master` as `{}` rather than `{"shipped": null}`. **This call is
    what `worker.md` used to reach through an umbrella named `judge`** — a function no phase
    ever declared, which also stood in for `claim_span` and for `primacy`'s `self_primary`;
    the umbrella is those two and this one (**d-ah-20260930-172658**).
  - `grade(ceiling: str, raise_: str | None, primacy: Primacy, body: str, log_dir, budget)
    -> Grade` with `letter: Literal["A","B","C"]` and `confidence: float`. **A typed call and
    not code**, because nothing in exsource computes a grade today: `brief.py:284-291`'s
    `format_grade` hands the worker the row's `ceiling` and `raise` **as prose** and the
    worker decides (read 2026-09-30), so a coded rule would need those two fields rewritten
    machine-readable across 24 rows — a table change the frame does not ask for. A letter
    from a fixed set is a typed answer, so G13 is satisfied without the value being sliced
    from anything. **The body is an input because the ceiling is a maximum and not a
    grade**: `SKILL.md:21` reads "Grade A/B/C by the row's ceiling and raise" and the output
    contract calls `why` "the judgement and the fact it rests on" (both read 2026-09-30), so
    what decides a letter *beneath* a ceiling is a fact on the page, and a call given only
    the row's two prose fields and `primacy` returns one letter for every body that row ever
    fetches. The body and **not `claim_span`'s or `shipped_span`'s spans**: those are slices
    of it and carry no fact this call cannot see, and consuming them would make `grade` the
    one entry point here that waits on two others. `raise_` is `null` on **all eleven active
    rows** — the only three that set it, `community-reddit`, `community-x` and
    `chinese-zhihu` (read 2026-09-30), are stubbed by G19 — and it stays in the signature so
    a row that sets one later is not silently dropped. **`facets` is not an input**: G24
    gives the facet count `rank` and nothing else, and `grade` is what `cmd_adopt` filters on
    (`run.py:2239`), so a count that moved the letter would be exactly the adoption gate G24
    refuses. G12's rows never `raise` on a jev judgement alone (**d-ah-20260930-174710**,
    which replaces **d-ah-20260930-172658**'s sentence listing `grade` among the helpers).
