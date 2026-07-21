# 2026-07-21 superdeepresearch: the coverage proof did not hold, and the doctrine said it did

Started as "reach sources beyond arXiv". The survey answered that question and then
displaced it: the constraint was not the number of indexes, it was that the single
index already in use was losing papers while every check reported green.

## What the survey found

No free, enumerable Chinese-language source exists. CNKI forbids crawling outright
(`robots.txt` is `Disallow: /`), Wanfang is a B2B contract funnel, CQVIP exposes no
API, ChinaXiv's OAI endpoint answers `You have no right to access`, NSTL is anti-bot
gated. Two independent investigations converged on this. OpenAlex's Chinese-language
index is inherited from Crossref DOI deposits and frozen at 2014 for the two flagship
CS journals checked, holding roughly 1-8% of CNKI's self-reported volume.

For AI specifically the gap is smaller than it looks: top-venue papers are 25%
China-affiliated and 1% Chinese-language, and DeepSeek-V3/R1 and Qwen3 all resolve on
arXiv. What CNKI holds exclusively is lower-tier applied work, which no free route
reaches. Recorded as a wall, not a todo.

Integration was measured rather than argued. Over the agent-experience criterion,
window 2026-07-01..21: OpenAlex and S2 added 137 records past arXiv's 326, which
abstract triage cut to 26 in, which primary-source verification cut to 6 CONFIRMED
and 2 substantive. Eight of the 26 were Zenodo self-deposits; one cited three
references that do not exist in Crossref, another lists `Claude.ai` as first author.
Measured limits: OpenAlex holds 89% of arXiv's records and its own search returns
only 60% of what it holds, so it complements arXiv and cannot replace it.

## What displaced it

The measurement kept surfacing defects in the existing single-source line.

- `abs:` never searches titles. `arXiv:2607.13091` (Microsoft, compares itself to
  Reflexion/ExpeL/Voyager) carries none of the 26 predicates' vocabulary in its
  abstract; both matching terms are in its title. Live: `(ti:X OR abs:X)` recovers
  15 records, loses 0.
- The declared window outran the index. A run declaring 07-01..21 held nothing past
  07-19. `total == returned` passes trivially over an empty window, and because
  windows are disjoint by doctrine, the next run starts past those days forever.
  Live: 15 records exist in 07-20..21 that the run never saw.
- The partition proof never ran. `verify_partition` had one call site, inside
  `bisect_window`, reachable only above a 10000 ceiling; the largest predicate was
  156 hits. Confirmed by execution, not reading: 26 predicates, 0 calls.
- Three of 26 predicate arms matched nothing over 21 days, one named for the
  criterion's own subject, and no artifact said so.
- `report.py` rendered `coverage proof ok` as a hardcoded string taking no input from
  any proof artifact, on the same line as "焼き出しは決定論".

Live acceptance after the fix: 30 unique recoveries on a base of 326, roughly 9%,
every one of them lost while the pipeline reported complete.

## What shipped

trawl `enumeration-integrity`, 7 commits, 22 tests: a fifth malformation gate
refusing `abs:`-only predicates (refusal, never rewrite, so `approval_hash` stays
meaningful); the partition check on every predicate against an independently measured
span total; a persisted run manifest carrying window totals, per-predicate hits, dead
arms and the watermark; and the window terminating at the observed watermark instead
of the requested date.

superdeepresearch: `report.py` reads the manifest, renders dead arms and the effective
window, and refuses an unresolvable `--manifest` rather than degrading into a page
indistinguishable from a correct run. SKILL.md carries the `(ti:X OR abs:X)` form and
the watermark rule.

`verify_partition` now raises only on `got < parent_total`. Over-count is the benign
direction (arXiv announcing mid-sweep) and used to abort a whole multi-predicate
sweep; given the module's measured 429 history, discarding completed work costs more
than the race. The delta is recorded, not discarded. This narrows the check: a real
hole masked by a larger concurrent announcement now passes silently.

## Recorded against the process, because it is the point

The branch reproduced its own target defect. The fix added to SKILL.md: "The next run
starts at that watermark" — automation nobody wrote — and neither documented command
passed `--manifest`, so the manifest was produced by no documented invocation and the
whole rendering half was unreachable. Three task reviewers passed it because each saw
only its own diff. Only the whole-branch pass could see it. Now rewritten to state
what the operator does by hand.

Six defects were in the plan text rather than the implementation: a duplicate escape
helper, `datetime.date` on an imported class, a mismatch test that could never fire,
an invisible type narrowing, a reuse test that passed identically on reverted code,
and a doctrine replacement that deleted four live predicate rules unrelated to the
change. Two were caught only because implementers refused to apply a brief they
judged broken. The measurement that opened the investigation was itself wrong once:
a `+136%` claim collapsed to `+4.6%` once an unparenthesized `OR` predicate stopped
letting the date filter bind to one arm.

Known gap, deliberately unprotected: both `--manifest` flags can be deleted from
SKILL.md with both suites green. A test would have to invoke trawl from this repo.
Recorded as known rather than assumed.

Deferred: multi-index integration (measured at 2 substantive papers for +33% triage
cost, and it needs provenance labelling because Zenodo self-deposits are
indistinguishable from papers at the abstract layer), and the `coverage proof ok`
literal plus the rest of the report-honesty workstream.
