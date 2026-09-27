# Phase 8 detail: the owner's two files, and the run shape

This file holds the parts of Phase 8 of `_dev/plan/exsource-jev.md` that are specification
rather than deliverable: the exact shape of the two files the owner writes by hand, the
reason the machine is not allowed to decide coverage, and the three `run.py` CLI facts the
sweep block depends on. The phase itself carries the field names, the buckets, the five
reach tests and the two escalations; it names this file and an executor reads it before
writing `verdict.py` or issuing the sweep.

It exists because the phase was 260 lines and the cap is 200 (grill-plan SKILL.md, the
200-line phase cap). Nothing here is new; every line was lifted out of the phase.

## The two files the owner writes, in full

Both live in the run directory, both are plain JSON arrays, and both are written by hand.
Neither is generated, validated into existence, or filled in by an executor: a list an
executor helped assemble is not the independent judgement done_criteria (4) asks for.

`owner-picks.json` — one object per page the owner judged excellent, **four** string
fields, none empty:

```json
[
  {"url": "https://arxiv.org/abs/2509.01234",
   "site": "arXiv",
   "why": "the only paper that measures the guard under a real adversary",
   "row": "literature"},
  {"url": "https://someone.example/blog/agent-guards",
   "site": "someone.example",
   "why": "names the three failure modes the papers miss",
   "row": "none"}
]
```

`url`, `site` and `why` are the three the frame names. `row` is the fourth and it is the
owner's answer to 「この件はどのソース行が拾うべきだったか」: either an `id` present in
`reference/sources.json`, or the literal `"none"`.

**The machine never decides coverage.** It does not test the url's domain against a row's
`route`, and it could not: of the 24 rows, 11 name a domain in `route` and 13 do not,
`web-general` and `web-chatgpt` among them, so a domain test would answer "covered" for
everything or for almost nothing depending on which way it broke. `row` is the line, the
owner draws it, and `verdict.py` counts.

A `row` value that is neither `"none"` nor an id in the table is an **error**, not a silent
`"none"`: `verdict.py` exits 2 with `BAD-ROW-ID <value>` and writes nothing. A typo that
fell through to `"none"` would quietly move a pick out of the denominator and make the
criterion easier than the owner wrote it.

`x-leads.json` — the urls the owner found on x by hand (G17), urls only:

```json
[{"url": "https://x.com/someone/status/1234567890"}]
```

No `site` and no `why`, because these are leads for the run to follow and not pages being
judged. An empty array is valid and is what a run makes when the owner searched x and found
nothing worth handing over.

## The five reach tests

A `graded` pick is reached when **any** document in **any** `waves/NN/new.json` satisfies at
least one. They are tried in no particular order — one hit is enough — and each covers a
different half of the frame's 「同等」.

| | test | which half of 「同等」 |
|---|---|---|
| a | `canon.key(doc["url"]) == canon.key(pick["url"])` | 同じページ |
| b | `doc["terminal-url"]` is non-null and its `canon.key` equals the pick's | 同じページ, reached through a pointer |
| c | both `canon.project_key`s are non-`None` and equal | 同じ一次ソース |
| d | `canon.key(pick["url"])` is in `doc["merged-from"]` | Phase 6 folded that exact url into this document |
| e | `doc["master"]["shipped"]` is a url whose `canon.key` or `canon.project_key` equals the pick's | the document named the pick's artefact as the thing it ships |

Test (d) is why the reach check runs after the merge and not beside it: a pick whose page was
folded into a survivor is reached, and `merged-from` is the only record that it was. Test (e)
is Phase 5's self-primary fix seen from the other end — a release page the owner picked is
reached by the document that names it as what it ships.

## Documents, and not adopted rows — the two citations

This is the one place the earlier frame went wrong. `gate.rows_for_run` (`gate.py:115-126`)
returns only rows carrying `row["run"] == <this run>`, and a document the run found that
`seen-in-shelf` folded into an older row appends to that row and creates none
(`run.py:2244-2264`). A run scored on its rows is therefore penalised for agreeing with the
shelf. `new.json` holds every document the wave produced, adopted or not, so the reach of a
run is read there and nowhere else.

## The run shape: the three CLI facts

`run.py` has no one-shot sweep command, so the sweep is its subcommands in order, exactly as
an ordinary run issues them, with `EXSOURCE_SOURCES` pointing at the edited table (Phase 7).
Three details of that CLI are written out because getting any of them wrong makes the sweep
block silently wrong rather than failing:

- **The run id is not chosen, it is derived.** `run.py new` takes no `--run`:
  `run_id = f"r-{dt.date.today().strftime('%Y%m%d')}-{slug}"` with `slug = args.target`
  (`run.py:1075-1076`, read 2026-09-25). So `--target jev-proving` fixes the id, and the date
  is **local**, not UTC — a block computing it with `date -u` would look in the wrong
  directory for one hour a day. `--question`, `--target` and `--genre` are all required.
- **`--classes` is omitted on purpose.** `classes = csv_list(args.classes) if args.classes
  else active_ids()` (`run.py:1085`), so leaving the flag off selects every `active` row in
  whatever table `EXSOURCE_SOURCES` names. A written-out list would go stale the moment
  Phase 2's `measure.py --apply` stubs a row on measurement.
- **`run.py wave` takes no `--wave`.** Its arguments are `--shelf --run [--force]`; it
  advances to the next wave itself. `adopt` is the one that takes `--wave`, and it is called
  on **wave 01 only** — G13: 「wave 00 is never adopted」, and Phase 7b's `wave0_unadopted`
  check BLOCKs a run that adopted one.

## Why the dead-url case is reported rather than checked

A pick's page may have gone (moved, deleted, paywalled) between the owner's search and the
run. It stays in the denominator and the run misses it. Nothing in this plan opens the url to
find out, and nothing may: a direct GET is barred by G1 and reading the page is barred for
main by G6. The miss is reported as a miss, and which kind of miss it was is the owner's to
judge on escalation 1. This is stated rather than papered over, because an executor who
"verified the url was dead" would have broken a Global Constraint to do it.

## verdict.py: the CLI and the verdict.json shape

**`verdict.py`'s CLI**:
```
verdict.py --shelf <dir> --run <run-id> [--out <file>]
```
It writes `<shelf>/runs/<run-id>/verdict.json` and `<shelf>/runs/<run-id>/table-gaps.json`,
prints one line per check, and exits **0** when all four pass, **1** when any fails, **2** on
malformed input. `--out` duplicates `verdict.json` elsewhere for a test; the run directory copy
is always written.

`verdict.json`:
```json
{"run": "<run-id>",
 "one_merge_independent": {"pass": true, "survivor": "<canon key>", "folded": "<canon key>"},
 "two_main_unread":       {"pass": true, "gate": "PASS"},
 "three_no_foreign_api":  {"pass": true, "gate": "PASS", "binaries": ["git", "jev", "jev-browser"]},
 "four_picks":            {"active": true, "graded": 9, "reached": 9, "missed": [],
                           "handed": 2, "gaps": 3, "pass": true},
 "pass": true}
```
`missed` entries carry `url`, `row` and `site` — enough for the owner to see which row was
expected to reach what, and no `why`, because a miss list is not the 指摘.

## The stub-row escalation

Both SNS rows are `stub`s after Phase 2 (G19), and `community-x` is the case this escalation
exists for: a post the owner found on x and did **not** put in `x-leads.json` lands in the
`graded` bucket with `row: "community-x"`. No run can reach it, because no worker opens an x
page in this plan at all — so done_criteria (4) would fail on a row the owner themselves
retired from dispatch, which is a failure about bookkeeping and not about the run.

It is detected before the sweep rather than after because the alternative is expensive and
uninformative: a full two-wave run, then a miss the owner can only resolve by editing the pick
list they wrote before the run. `--precheck` costs one file read.

The three answers are genuinely different and only the owner can pick:
- move the url into `x-leads.json` — the pick becomes `handed` and leaves the denominator,
  which is right if the owner does want the run to follow it;
- change its `row` to `"none"` — the pick becomes a 指摘, which is right if the owner's point
  is that no row covers this and one should;
- reopen the row — which is a change to the source table, and the frame puts rewriting the
  candidate source set outside this work.
