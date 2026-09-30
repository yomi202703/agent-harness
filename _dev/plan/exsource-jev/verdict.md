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

`x-leads.json` — for each post the owner found on x by hand, **the url of the primary source
that post points at**, never the post itself (G17, owner's ruling of 2026-09-27, said#37):

```json
[{"url": "https://arxiv.org/abs/2601.01234"},
 {"url": "https://github.com/python/cpython"}]
```

No `site` and no `why`, because these are leads for the run to follow and not pages being
judged. An empty array is valid and is what a run makes when the owner searched x and found
nothing worth handing over. A url whose host is `x.com`, `twitter.com` or `mobile.twitter.com`
(leading `www.` removed, case-folded) is **refused**: `run.py` dies `LEAD-X-URL <url>` at the
fold, before any pointer file is written. Two consequences worth stating, because each is
someone's expectation being denied. The owner does two things per post, not one — read it, then
open what it links — and a post that links to nothing is simply not a lead. And the run holds no
record of which post a lead came from: the pointer's `from-post` is the literal string `owner`,
not a url, so a later reader cannot trace a lead back to x.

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

## Documents, and not adopted rows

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

**`verdict.py`'s CLI** — two modes, and they share nothing but the argument parser:
```
verdict.py --shelf <dir> --run <run-id> [--out <file>]     # the grading run
verdict.py --shelf <dir> --run <run-id> --precheck         # the stub-row read, before the sweep
```
The **grading run** writes `<shelf>/runs/<run-id>/verdict.json` and
`<shelf>/runs/<run-id>/table-gaps.json`, prints one line per check, and exits **0** when all four
pass, **1** when any fails, **2** on malformed input. `--out` duplicates `verdict.json` elsewhere
for a test; the run directory copy is always written.

**`--precheck` computes no check and writes no file**, and this is the whole of why it can run
where the sweep calls it — before the first `wave`, when no `waves/NN/new.json` exists and every
one of the four checks would be false for want of input rather than for cause. It reads
`owner-picks.json` and `reference/sources.json`, validates each pick's shape and `row`, and:

- exits **0** printing `PRECHECK-OK <n>` for `n` picks read, when no pick names a `stub` row;
- exits **3** printing one `STUB-ROW <id> <url>` line per offending pick (Escalation 2);
- exits **2** on malformed input — `BAD-ROW-ID <value>` for a `row` that is neither `"none"` nor
  an id in the table, or a pick missing one of the four fields.

An absent `owner-picks.json` is `NO-PICKS <run-id>` and exit **0** in either mode: the frame's
「置かれていないrunは今までどおり終わる」. Exit **1** is never returned by `--precheck`, because
there is no check to fail; an executor reading exit 1 from it has run the wrong mode.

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
- put the primary source that pick points at into `x-leads.json` — an x url itself cannot go
  there (G17) — and the pick becomes `handed` and leaves the denominator,
  which is right if the owner does want the run to follow it;
- change its `row` to `"none"` — the pick becomes a 指摘, which is right if the owner's point
  is that no row covers this and one should;
- reopen the row — which is a change to the source table, and the frame puts rewriting the
  candidate source set outside this work.

## The study guide: wave 01 only, and two assertions the gate does not make

The sweep runs `runhelp.py write-study` then `gate.py check study_present` between `rank` and
`qa`, **on wave 01 and not on wave 00**. Three measured facts fix that, and an earlier draft of
`checks/phase8.sh` had the wave-00 pair in it and was inert:

- `write_study` returns before writing anything when the wave is 0 — `if wave_n == 0: return`
  (`run.py:883-884`, read 2026-09-27). There is no wave-00 skeleton to fill, by design.
- `check_study_present` skips every wave below 1 — `if wave_int(wave) < 1: continue`
  (`gate.py:739-740`). A wave-00 assertion checks nothing.
- The order matters only before `qa`: `_note` routes every complaint into `decisions` rather than
  `bad` once `qa.md` exists (`gate.py:748-754`), so after qa an unfilled guide is a non-blocking
  decision and `gate.py all` reports it instead of failing on it.

Two more things the check does **not** decide, each asserted beside it because the check's own
pass is cheaper than it looks:

- It returns `PASS, f"waves {checked}"` (`gate.py:774`) and `checked` counts only waves that are
  at least 1, hold at least one non-word-only document and are ranked (`gate.py:739-744`). A run
  whose one graded wave failed any of those prints **`PASS waves 0`** — a pass over nothing. So
  the sweep greps `^PASS waves [1-9]`, never a bare `^PASS`.
- Of the guide's contents it asks only for a line matching `^## 節` (`gate.py:765`) and for
  between 1 and `STUDY_MAX_QUESTIONS` filled questions (`:768`). Every other `{{...}}`
  placeholder may still be in the file. So the sweep also reads the wave's one `study.<lang>.md`
  and fails on any remaining `{{`. The language suffix is `shelf_mod.detect_lang(question)`
  (`run.py:896-897`), which the script cannot recompute, so it globs `study.*.md` and requires
  exactly one match.

## How the sweep script resolves the run id

`run.py new` takes no `--run`, so the id is `r-<local date>-<TARGET>` and a function of the day
the directory was created on (`run.py:1075-1076`). `checks/phase8.sh` runs up to three times
against one run — the pause before the owner's files, the sweep, and the report possibly the next
day — so it **resolves** the id rather than recomputing it, and the two modes resolve differently:

- **sweep** (no `--report`): today's `r-<date>-<TARGET>` when that directory exists or when no
  run under this target exists at all (it is about to be created); otherwise the single existing
  run under the target; otherwise `RESOLVE-AMBIGUOUS` naming the candidates.
- **report** (`--report <path>`): the single run under the target that carries `verdict.json`.
  Not today's, which is the round-43 draft's bug: a sweep finished yesterday and an empty
  directory created today are both `r-<date>-<TARGET>` candidates and only the graded one has a
  verdict, so preferring today's writes the report about the wrong run without saying so.

- **recover** (`--recover`): resolves like the sweep, because what it must read is the halfway
  run under `TARGET`. Its destination is not resolved at all — see below.

`RUN=<run-id>` in the environment overrides both outright, and it is the answer the ambiguity
message names because `TARGET` cannot settle two dated directories that share one: a sweep
finished yesterday and a directory created today under `jev-proving` are both candidates.

## The one recovery from a halfway run

A sweep that died after wave 00 cannot be resumed step by step — re-issuing `run.py wave`
advances the wave instead of retrying the step that failed (`run.py:1046-1053`) — so the recovery
is a fresh run carrying the owner's two hand-written files over unchanged. The same recovery serves
a run that **finished** and failed a gate: `phase8.sh` sets `set -e` and runs `gate.py all` before
`verdict.py`, so a BLOCK ends the run with no `verdict.json` and the owner's files stranded in a
directory `run.py new` refuses (`RUN-EXISTS`). The mode's guard asks only that `waves/00/new.json`
exist, which is true of both, because what it carries is the owner's files, not a wave. `phase8.sh` **executes**
that as `--recover` rather than printing it as a recipe, and each of the three things the mode does
differently closes a defect a printed recipe cannot:

- The suffix is advanced by this process, in a loop `n=2..99`: a suffix any dated run already sits
  under is skipped by glob, and a `RUN-EXISTS` (`run.py:1079`) from `run.py new` advances past one
  another session took in between. Any other failure from `new` stops the mode. A *printed*
  `TARGET=<derived>` is baked, so re-running it re-selects the suffix already found occupied.
- The destination is the directory this process just created, found by the glob that was empty one
  line earlier and required to match exactly one. So the owner's files can never be copied into a
  run another session made, and no `r-$(date +%Y%m%d)-<target>` can be invalidated by a midnight.
- Exhaustion is `RECOVER-EXHAUSTED` with a runnable alternative under a fresh suffix base, naming
  the halfway run with `RUN=` so nothing has to be resolved. A loop that merely stopped on the
  occupied `-r99` left the printed instruction false and no alternative at all.

It then hands over with `exec env -u RUN TARGET=<derived> …`: `RUN` is stripped because the `RUN=`
it was given names the **halfway** run, and left in place it would send the sweep straight back
into the directory the mode exists to leave behind. `RECOVER-REPORT` prints the matching
`--report` command before the handover, since after it the derived target is the sweep's.

## What the report must satisfy

`checks/report.sh` decides these five against `verdict.json` and `table-gaps.json`, and they are
all it decides. Each exists because main writing a sentence in place of a moved string is exactly
what the report cannot be allowed to do (G6).

1. **Every url named in the report is already in one of the two files.** A url in neither is a
   url main produced.
2. **Every gap appears whole and as one entry**: `url`, `site` and `why`, each byte-identical to
   `table-gaps.json`, inside the same **one** bullet or **one** table row. A heading, a prose
   block, or three fields spread over three bullets each fail — the owner's three sentences were
   written as one item and a reader must see them as one.
3. **Every `missed` url is listed.** A failure the report does not name is a failure the owner
   does not read.
4. **The four verdicts are a two-column table**, one row per check, the second cell exactly one
   token of `PASS`/`OK`/満たす/達成 or `FAIL`/`BLOCK`/未達/不合格 and nothing else. No row, two
   rows, or a two-token cell each fail. And **only rows are verdicts**: a line naming a check may
   not carry a verdict token anywhere else in the file, because a table saying `PASS` beside a
   sentence saying it failed would pass while the owner reads the sentence.
5. **Each count is a whole number next to its own label**, in either order, with **only
   punctuation and whitespace between them** — at most four characters, none of them a digit, a
   letter, a kana or a kanji. So `graded: 9` and `9 (graded)` and 「到達: 8」 and 「8(到達)」 all
   read as the count, and 「母数は 9 件」 does not: write 「母数: 9 件」. The labels are the eight
   the check knows: `graded`/母数, `reached`/到達, `handed`/渡した, `gaps`/指摘, each **bare**. An
   ASCII label carries whole-token boundaries, so `unreached: 8` is not `reached: 8`; a Japanese
   label may not be preceded by kana or a kanji nor followed by a kanji, so 未到達 is not 到達 and
   到達件数 is not either. The gap is punctuation-only for the same reason the boundaries exist
   and not for tidiness: **no mechanical rule can read a negation**, and 「到達せず 8 件」,
   「到達なし: 8」 and 「到達していない 8 件」 each state the opposite quantity in a few kana. A
   number the right distance from the wrong label is not the count, and a correct number in a
   paragraph of its own is next to nothing.

`checks/report-fixtures/run.py` is where these five stop being prose: 27 hand-written reports, 3
that must pass and 24 that must fail with a named reason, one per way a looser draft of the check
let a report through. It takes nothing from the shelf, and **`checks/phase8.sh` runs it** before
it hands the report to `report.sh`, so a regression in the checker fails the phase rather than
waiting for a reader to notice:

```bash
python3 _dev/plan/exsource-jev/checks/report-fixtures/run.py   # prints FIXTURES-OK 27
```
