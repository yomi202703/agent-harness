# exsource-jev — audit trail

Plan: `_dev/plan/exsource-jev.md`.

**Two loops, one state directory.** The frame was revised on 2026-09-29 and the audit
reopened from round 1 against a rewritten draft, so this file holds two records that share
the slug `exsource-jev-a41e491b`:

| loop | rounds | closed by | ledger on disk |
| --- | --- | --- | --- |
| first, pre-revision | 1 to 55, 2026-09-22 to 2026-09-29 | an owner decision, not a zero (`d-ah-20260929-215049`) | `~/.claude/seats-rounds/exsource-jev-a41e491b/prev-loop/` -- the round directories only; **its `rounds.json` did not survive the reopening**, so the sections below are the only record of its counts |
| second, post-revision | 1 onward, 2026-09-29 to 2026-09-30 | see *The second loop* | `~/.claude/seats-rounds/exsource-jev-a41e491b/rounds.json`, live |

Everything from *Input gate* down to *Round 55* is the **first** loop. The second loop's
record is the last section of this file.

## Input gate

- `grill/gate.py` exit 0; `slots.py q list --live` prints no row (53 questions bred,
  53 resolved).
- `frame_doubt.py diff` exit 1 on the first pass: `constraint: live-only
  「~/.local/state/exsource/material」`. The cold-read seat cannot derive a path the owner
  never typed. Resolved by moving the path out of the slot (the slot now says
  棚repoの外の作業用ディレクトリ, the owner's own words) and into the plan's G5, cited to
  `said #12`, which answered a question that named the path verbatim. Second pass: exit 0,
  all four slots `live-only 「」`.

## Research

`r-20260922-exsource-jev` on `~/Projects/exsource-shelf`, question "jev (TypeSafe System One)
を検索ワーカーに据える構成: ブラウザ操作の取得層、型付き判定による重複除去と主張一致判定、
並列ワーカーの出力契約。誰が何を実際に出荷したか。", `--since 2026-08-01`. Wave 00 shelf-only
(114 precedent docs, none on this topic). Wave 01: 7 sources dispatched, 5 ok, 2 holes
(`community-x` canary 22 != 27; `web-chatgpt` exit 1, prompt did not land in the composer).
61 returned, 49 new, 49 adopted. `gate.py all` → `GATE PASS decisions=1`
(`published_in_window`: 6 of 49 undated). Records committed as
`exsource: r-20260922-exsource-jev records`.

## Self-audit before the seats

Run against the slot table and the skill's own checklist. Found and fixed in the draft:

1. Coverage — the constraint line `残した材料を読むのは統合判定のjevだけ` was not carried:
   Phase 5 compared only claim spans and never read a body, which made the material's
   persistence pointless. Phase 5 now has two passes, the second reading `material.body`.
2. Coverage — `ログインや投稿など状態を変えるボタン操作` had no binding rule. Added G14.
3. Coverage — nothing said what happens to the remaining grok binds. Added G15.
4. Placeholders — Phase 7 carried `r-<yyyymmdd>-attack-guards-jev` and
   `d-ah-<yyyymmdd>-<nnn>`. Both replaced by derivations the commands compute.
5. Validation decidability — every `pytest` line ran unchained, so a phase could print
   `PHASE-N-PASS` after its tests had failed. All seven chained with `&&` / `|| exit 1`.
6. Validation decidability — Phase 6's `QURL-OK` line printed a value for a reader with
   nothing gating on it. Relabelled in place as a measurement that selects an alternative,
   and kept out of the pass chain.
7. Validation decidability — Phase 3 and Phase 6 referenced a fixture shelf and a smoke run
   no phase created. Both now appear in their phase's Targets, and Phase 3's gate check
   points at the fixture shelf rather than the production one.
8. Quoted facts — re-read every cited line. `try_transplant`'s early return is at
   `run.py:2162-2163`, not 2161-2163. `d-ah-20260916-005` sets a 200-character ceiling on
   `why` that the draft did not mention; the `minLength: 24` floor is now stated as a floor
   under that ceiling, and the claim span is capped at 180. The HEAD-then-GET retry the plan
   deletes was added by `d-ah-20260909-002`; now cited. `web-chatgpt` was added by
   `d-ah-20260915-010`; the reversal is now named.
9. Shell — all eight fenced `bash` blocks pass `bash -n`.

## Generation 1

Seats: `coldread` (coverage), `assumption` (interfaces), `attacker` (validations),
`citation` (quoted sources). Runtime grok.

**Round 1** — `seats-rounds exsource-jev-a41e491b round 1: 49 findings (coldread=13,
assumption=14, attacker=12, citation=10), 49 without disposition — NOT ZERO. DO NOT STOP`

Changed: the plan was restructured from 7 phases to 8 in dependency order (runtime, rows +
measurement, acquisition, judgement, self-primary, merge, wiring, comparison). Round 1's
sharpest finding was a genuine ordering inversion — a phase formatted five row fields that
a later phase defined, so an in-order executor could not run its own validation. Beyond the
reorder: every validation block gained `set -e` and `mktemp` intermediates so no step can
print PASS after a failure; every run id is now captured from `run.py new`'s stdout instead
of reconstructed from `date.today()`; every new gate check is registered in both
`CHECK_NAMES` and `CHECKS`, with an explicit registration assertion, because `gate.emit`
prints BLOCK for an unknown name; `jevctl` joined the binary allow-set; `material.clone`
was added for `code-github`; `<n>.visit.json` is persisted so liveness comes from the
browser that read the page rather than from a second HTTP fetch; and SKILL.md's live
"fill each `claim:` line" instruction is named and replaced, because it is the sentence
that would have made main read a page.

Refuted, 2 of 49, both re-measured rather than argued:
- `r1-citation-6` — the seat read `git check-ignore`'s exit code as "ignored". Measured in
  `~/Projects/exsource-shelf`: the command prints `.gitignore:15:!runs/**` and exits 0.
  Exit 0 means a pattern matched, negation included; the path is tracked, as that day's
  `git add runs/<run-id>` commit proves.
- `r1-citation-9` — the seat counted `index.md` lines (1399) and derived 1350. The row set
  is `rows/*.json`: 1398 files, 49 of them this run's, so the historical remainder is 1349.

Folded, 47 of 49. One of them, `r1-citation-5`, was folded rather than defended: the seat
disputed a quoted README sentence in G14, and no local copy of that README survives in this
session to re-derive it from. Under this skill's own rule — a quoted fact needs a second
route before it enters the plan — the quote was deleted. G14 now rests only on the driver
stop-rule this plan implements, which never needed it.

**Round 2** — `seats-rounds exsource-jev-a41e491b round 2: 26 findings (coldread=5,
assumption=9, attacker=8, citation=4), 26 without disposition — NOT ZERO. DO NOT STOP`

Changed: 26 findings, all folded, none refuted. The structural one was the same class of
defect round 1 found, one level down — the acquisition phase's own smoke imported the
judgement module that a later phase created, so an in-order executor hit `ImportError`
before its validation could print. The two phases were swapped: judgement depends on
nothing but a fixture body, so it is now Phase 3 and acquisition Phase 4.

The round's most useful finding was that `main_unread`'s third clause had no file to read.
It grepped a "transcript" of main's reads, and no such log exists anywhere in this skill —
`dispatch.py` writes the worker's output and a scratch cwd, nothing about main. The check
is now structural and three-clause: shape (`why` within 200 characters on the wave's
`new.json` docs, no `body`/`text` key), provenance (the adopted row's `claim` must be
byte-identical to the wave doc's, because main cannot improve a claim without reading the
page), and leakage (`explain.md` / `study.*.md` must not contain the material root path,
nor any 200-character run that appears verbatim in a persisted body). The third clause is
what actually catches a read, and it is checkable only because Phase 4 persists the bodies.

Four findings were measurements this session re-derived rather than argued about:
`gate.py check` takes `--shelf`/`--run` and has no `--run-dir` (`gate.py:858-862`), so the
planted-`curl` negative now builds a throwaway shelf under `mktemp -d`; `qa --stop` dies
`REASON-REQUIRED` without `--reason` (`run.py:2031`); `SKILL.md` line 17 already contains
the words "talk material", so a `grep -q 'material'` proved nothing and the check now greps
the new sentence plus a negative on the old one; and the BSD `grep` alternation was written
`\|`, which this plan's own self-audit rule 5 forbids.

Two citation findings disputed facts about packages that are not installed on this machine,
so both were folded in the direction that stops depending on the disputed fact at all: the
jev-browser action list is now read off the trace instead of written into the plan (and
G14's stop rule gained a clause against an `executed_action` named `submit`), and the
`TYPESAFE_BASE_URL` citation was replaced by "read it off `jev config`". A third adopted
`jev match`'s own three decisions — `same`, `unclear`, `different` — rather than the
cookbook's level names.

Also folded: both task sentences are now written out in full with a per-row noun table;
`measure.py --apply` exempts `community-x` by name so the script can no longer stub the row
its own Escalation protects; `source`, `claim` and `shipped` became first-class doc keys;
the dispatch argv is written out in full; and the merge fixture gained an `expect` block so
the check asserts the phase's Acceptance by name instead of counting survivors.

**Round 3** — `seats-rounds exsource-jev-a41e491b round 3: 26 findings (coldread=6,
assumption=7, attacker=6, citation=7), 26 without disposition — NOT ZERO. DO NOT STOP`

Changed: 26 findings, all folded, none refuted. Two would have stopped an execution cold.

The first is that Phase 8 could not have passed as written. `sources_fetchable` and
`main_unread` skipped "rows adopted before this plan" — a rule keyed to *when* a row was
adopted. But the comparison's grok baseline is a **new** run producing new rows, with no
`visit.json` and no jev-written `claim`, so it would have failed both checks while Phase 8
demands a `GATE PASS` on both sides. The skip is now keyed to *which worker produced the
doc*: no `jev` key means `SKIP non-jev`.

The second is that `main_unread`'s new leakage clause BLOCKed the correct behaviour. `rank`
writes the unabbreviated claim span into `explain.md`'s `claim:` line, and an unabbreviated
span *is* a verbatim run of the body — so the clause round 2 added would have BLOCKed every
run that followed the skill. It now scans only prose main wrote, excluding the `claim:`
lines and the study guide's quoted-claim positions. Round 2's fix created this; round 3
caught it. That is the loop working.

Five more were measurements re-derived in this session, each contradicting something the
draft asserted:
- `run.py:622-637 source_queries` keeps only items that are dicts with a `text` key, so the
  comparison's `shared` list of bare strings would have dispatched **both sides with an
  empty query list** and measured nothing.
- `brief.py:15` is a fourth `SOURCES_PATH`, and `run.py` shells `brief.py` every wave, so
  the baseline's briefs would have rendered from the edited jev table.
- `run.py:2243` takes the shelf row's `claim` from the `explain.md` section's `claim:`
  line, not from the payload; the fallback to the canon key is silent, so an executor who
  left `rank` alone would have shipped rows claimed by their own URL and seen no error.
- `next_wave_to_run` returns 0 while no wave has a `new.json` (`run.py:1045-1052`), so
  wave 00 needs no previous `next.json` — the draft said it did.
- `additionalProperties` is `false` on `docs.items`, and the contract edit declared only
  four of the seven keys Phase 4 emits.

Also folded: step 5 of the acquisition phase is now written as code, because the draft
named four judgement entry points and called two, leaving `why`, `grade` and `claim` with
no producer; `jevjudge.matched_tokens` was added as the declared producer for
`compose_why`'s first argument; all three new gate checks now carry a planted negative, not
just `no_foreign_api`, so an always-PASS stub fails the phase; and three citation findings
about the uninstalled jev-browser were folded in the direction that stops depending on the
disputed detail — `tools_list` is now the distinct action kinds observed in the trace, and
G14's stop rule matches the action *kind* after stripping the element suffix, so it fires
whether the trace writes `submit` or `submit_e7`.

**Round 4** — `seats-rounds exsource-jev-a41e491b round 4: 22 findings (coldread=3,
assumption=7, attacker=4, citation=8), 22 without disposition — NOT ZERO. DO NOT STOP`

Changed: 22 findings, all folded, none refuted. This round was mostly the draft failing to
agree with itself after round 3's edits, which is what a same-seat generation is for.

Two edits round 3's dispositions *described* had never reached the file: G14's kind-strip
for `submit_e7` and the `tools_list` rewrite were both in a patch batch that aborted on an
assertion before writing, so the notes claimed a change the plan did not carry. The
citation seat caught both. They are in now, verbatim.

A third was a real reversal of a round-3 decision. Round 3's note said `claim` was not a
contract key; but step 5 writes `doc["claim"]` on every payload and `additionalProperties`
is `false` on `docs.items`, so the first real payload would have failed the schema. `claim`
is declared, and the contract check now looks for all six keys instead of four.

The round's structural finding is the same family as rounds 1, 2 and 3, and the fourth
instance of it: Phase 7's planted negatives read a `new.json` and an adopted row from Phase
4's smoke — but that smoke calls `jevworker.py` directly and writes to a temp file, so it
has neither, and both negatives would have raised `StopIteration`. Phase 7 now builds its
own wired run, `new` through `adopt` on one class, because Phase 7 is the first phase at
which a real run is possible: it is the phase that wires the worker into `dispatch.py`.
The two run helpers moved out of Phase 8 into a new Phase 7 `runhelp.py` for the same
reason — Phase 7 needed them first, and leaving them in Phase 8 would have been another
backwards dependency.

Three more measurements re-derived here, each against something the draft asserted:
- `run.py:1106-1116` already writes `shared` as `{text, lang}` objects, so Phase 7's
  "pair each string with the wave's language" would have dropped or stringified every
  query on both sides. The conversion is now `run.py`'s own `source_queries`.
- `output-contract.json` types `master.shipped` as `string` and does not require it, so
  `{"shipped": null}` would fail the schema. A doc with no shipped artefact emits
  `master: {}`.
- `write_study` (`run.py:875`) leaves `{{shipped}}`, `{{numbers}}` and `{{proposal}}` for
  main and never copies a claim span — so excluding "quoted-claim positions" in
  `study.*.md` would have excluded exactly the commentary the leakage check exists to
  scan. The exclusion is now `explain.md`'s `claim:` lines alone.

**Round 5** — `seats-rounds exsource-jev-a41e491b round 5: 9 findings (coldread=1,
assumption=2, attacker=4, citation=2), 9 without disposition — NOT ZERO. DO NOT STOP`

Changed: 9 findings, three distinct defects, all folded. The count fell from 22 to 9 and
every finding was local — no phase moved.

All four seats independently found the same line: round 4 fixed the *prose* about
`master.shipped` and left step 5's code line writing `{"shipped": None}` underneath it.
The assignment is now conditional, with the schema reason stated beside it.

The one that removed code instead of adding it: `dispatch.py` was told to call
`run.py`'s `source_queries`, but `run.py:52` imports `dispatch` at module load, so the
reverse import is circular and would break every `run.py` command. Chasing it turned up
that no conversion is needed at all — `run.py:1314-1316` already writes
`<dispatch dir>/<source id>.queries.json` as `{"queries": [{"text", "lang"}, ...]}`, which
is exactly the shape `jevworker.run` iterates. The jev branch passes that existing path.

Two on the planted negatives, both measured: `next(glob)` could take wave 00's shelf-only
`new.json`, whose `docs` list can legitimately be empty, so the `main_unread` negative
would have raised `IndexError` instead of BLOCKing — it now names `waves/01/new.json` and
asserts the list is non-empty. And `gate.py:117-126 rows_for_run` iterates `<shelf>/rows`,
so a throwaway shelf holding only `runs/` would have handed `sources_fetchable` an empty
row set; the copy now brings the adopted rows too.

**Round 6** — `seats-rounds exsource-jev-a41e491b round 6: 6 findings (coldread=1,
assumption=2, attacker=2, citation=1), 6 without disposition — NOT ZERO. DO NOT STOP`

Changed: 6 findings, four defects, all folded. 49 → 26 → 26 → 22 → 9 → 6.

The one real gap: a partner row is never in `to_dispatch`, so `run.py` writes no
`<partner>.queries.json` — and `--queries` was a required flag, leaving the chase
invocation with no file to pass. `--queries` and `--pointers` are now declared as
alternatives with exactly one required, and the argv block is written out in both forms.

The other three were the same pattern as round 5: a fix that landed in one place and not
its neighbour. Round 5 made step 5 emit `master: {}` and left Phase 4's Produces still
typing it `{shipped: span or null}`. And both planted negatives were still approximate —
`adopt` writes no row at all when every hit is grade C or already on the shelf, so the row
copy would have died under `set -e` with nothing said (it now counts first and fails
readably), and a worker writes one visit per shortlist slot while `sources_fetchable` opens
only the visits adopted docs name, so planting on the first `rglob` match could leave every
visit the check reads untouched (it now takes an adopted doc's own `material.visit` path
and asserts the file exists).

**Round 7** — `seats-rounds exsource-jev-a41e491b round 7: 6 findings (coldread=2,
assumption=1, attacker=1, citation=2), 6 without disposition — NOT ZERO. DO NOT STOP`

Changed: 6 findings in two clusters, all folded. 49 → 26 → 26 → 22 → 9 → 6 → 6.

The first cluster deleted work, the way the `--queries` fold did a round earlier:
`run.py:1447-1448` already writes `<dispatch dir>/<file stem>.pointers.json`, and the
chase job carries no URL list at all (`run.py:1472-1482`), so a dispatch told to `mktemp`
one had no source for it. `--pointers` now names that existing path, and Phase 4's
`pointers` type is declared as `run.py`'s own `[{url, from-post, why}]`.

The second cluster started as a complaint about the planted negative and turned out to be
a hole under it. `cmd_wave`'s `new.json` item whitelist (`run.py:1617-1631`) copies a
fixed key set off the payload doc and drops everything else — so `material`, `jev`,
`self-primary`, `claim` and `extraction_problems` never crossed the wave boundary, and the
negative's `next()` would have raised `StopIteration` because **no** doc had a `material`
key. Every check this plan adds reads one of those keys. Phase 7 now widens that whitelist
by name.

Its sibling: `cmd_adopt` (`run.py:2299-2321`) copies `claim` and `master` onto the shelf
row and not `material` or `jev`, so the visit path exists only on the wave doc.
`sources_fetchable` now takes the adopted keys from `rows_for_run` and reads
`material.visit` off the wave record.

**Round 8** — `seats-rounds exsource-jev-a41e491b round 8: 5 findings (coldread=1,
assumption=2, attacker=1, citation=1), 5 without disposition — NOT ZERO. DO NOT STOP`

Changed: 5 findings, one defect and one leftover sentence, both folded.
49 → 26 → 26 → 22 → 9 → 6 → 6 → 5.

Four of the five are the same point, which is the round-7 fix finished properly: round 7
said `sources_fetchable` "looks each adopted key up in its wave's `new.json`", and a shelf
row has no document key to look up. Its `id` is `next_row_id`'s `<run>-<class>-<nnn>`
(`run.py:2299-2321`), which matches nothing in `new.json`. The join is now written out —
take the row's `source-urls`, `canon.key` each, select the wave docs whose own
`canon.key(url)` is in that set — and the planted negative uses the identical join, so the
test and the check cannot drift apart. A doc the join does not select is not adopted and is
not read, which is why an un-adopted grade C failure never BLOCKs.

The fifth was a sentence round 7 should have deleted: it still sourced `--pointers` from
the `needs-chase` list `_run_chase_jobs` receives, which would have rebuilt the very path
that fold removed.

**Round 9** — `seats-rounds exsource-jev-a41e491b round 9: 0 findings from all 4 seats
(coldread=0, assumption=0, attacker=0, citation=0) — converged`

`rounds.py count` exits 0. Nothing changed this round; no finding was raised to fold or
refute.

## Convergence

Nine rounds, one generation, same four seats throughout: 49 → 26 → 26 → 22 → 9 → 6 → 6
→ 5 → 0. 149 findings, 147 folded, 2 refuted on re-measurement (round 1's
`git check-ignore` exit code and the shelf's historical row count).

What the loop was actually finding, in order of how much it cost:

1. **Phase ordering.** Four separate instances, one per round for the first four rounds:
   a phase consumed what a later phase produced. The plan went 7 phases → 8, then swapped
   judgement ahead of acquisition, then moved two run helpers out of Phase 8 into Phase 7.
   Each was invisible to a reader and fatal to an in-order executor.
2. **Checks that could not fail.** Every gate check this plan adds now carries a planted
   negative in a throwaway shelf, and each negative was itself wrong twice before it was
   right — wrong glob, wrong shelf shape, wrong visit, wrong join.
3. **The existing code was repeatedly better than the plan.** Three separate folds deleted
   planned work once someone checked: `run.py` already writes the worker's queries file,
   already writes the pointers file, and already owns the only correct query conversion.
   The plan shrank each time.
4. **Assertions about files I could not open.** Every citation about the uninstalled
   jev-browser was eventually folded in the direction that stops depending on the disputed
   detail rather than defending it.

Two facts survived the loop as measurements rather than beliefs, and both are refutations:
`git check-ignore` exits 0 on a negation match (the path is tracked), and the shelf holds
1398 row files of which 49 are this sweep's, so the historical remainder is 1349.

## Not done

The second-wave `outside` seat (runtime `chatgpt`) did **not** run. `ask.py status` reports
the owner's ChatGPT desktop app unreachable on CDP port 9334, and `ask.py up` launches the
owner's signed-in application — not something this session starts unasked. Per grill-plan a
dead runtime is a hole, not a clean answer: the world-facing doubt those rows would have
checked is unchecked, and the convergence above is the four seated reviewers' only.


## Post-convergence change (2026-09-23)

One edit after the loop closed, prompted by an owner action rather than a finding.

The owner added the jev key to `~/.zshenv` under the name `JEV_API_KEY`. Measured the same
day: `JEV_API_KEY` is set in this shell, `TYPESAFE_API_KEY` is not — and the plan named
only the latter, in G3, in `preflight()` and in Phase 1's Escalation.

Which name the client reads could not be settled: neither `jevctl` nor
`@jkudish/jev-browser` is installed (`npm root -g` holds only `@earendil-works`), and the
shelf rows from the sweep carry no variable name. Rather than assume, the plan now accepts
either name and exports both: `jevenv.KEY_NAMES` is `("TYPESAFE_API_KEY", "JEV_API_KEY")`,
`worker_env()` reads whichever the shell provides and sets all of them, and `preflight()`
prints the name and source it resolved so the question is answered by measurement at
execution time. Two different values under the two names is a blocking reason, not a guess.

This closes a specific silent failure: a key that is present but under the unexpected name
would have been reported absent, and `JEV_PROVIDER=auto` would then have fallen through to
another vendor with no error — the exact breach of `jevのapi以外のapiは使わない` that G3
exists to prevent.

The four seated reviewers did not see this edit. It touches G3, one Produces bullet and one
Escalation line, and adds no phase, no check and no command.

## Measurement after the key landed (2026-09-23)

The owner approved installing the two pinned packages to settle the key-name question.
`npm i -g jevctl@0.2.3 @jkudish/jev-browser@0.4.1` succeeded (129 packages, 11s); the
commands land as `~/.local/bin/jev` and `~/.local/bin/jev-browser`, and the `jevctl`
package installs its command as `jev` — there is no `jevctl` executable.

Three things were settled by measurement rather than argument:

1. **The client reads `TYPESAFE_API_KEY` only.** `jev config` lists that name and never
   `JEV_API_KEY`. The plan's original name was right and the shell's name is not read.
2. **The silent fall-through is the default, not a risk.** Bare `jev config` on this
   machine prints `provider auto → openrouter`, `TYPESAFE_API_KEY unset`,
   `openrouter key source env`. With a valid jev key present under the other name, every
   call would have gone to OpenRouter and nothing would have errored. This is the exact
   breach of `jevのapi以外のapiは使わない` that G3 exists to prevent, and it was the
   machine's out-of-the-box behaviour.
3. **The key value is valid.** With `JEV_PROVIDER=typesafe` and the value mapped onto
   `TYPESAFE_API_KEY`, `jev config` reports `typesafe → typesafe`, `key source env`, and
   one live `jev classify` returned `model jev-1.13.0`, `provider typesafe`,
   `confidence 1`, `usage 315 in / 34 out`. G11's model id is now measured, not cited.

G3 and G10 were updated to these measurements. The dual-name mapping stays: it is what
bridges the shell's name to the client's, and the measurement above is why it matters.

## Citation re-measurement after the package landed (2026-09-23)

Three citations were folded during rounds 1-3 because the session could not open
`@jkudish/jev-browser`'s README to re-derive them. With the package installed, they were
measured. **Two seat findings were wrong and the folded text was right.**

1. `r1-citation-5` held that jev-browser fills password fields and declines only file
   inputs. README line 187 reads, verbatim: `Password and file inputs are never offered.
   Hover-revealed menus, keyboard actions (Escape, Enter on unstaged fields), multi-field
   form sequencing, shadow DOM, and iframes are out of scope for v0.1.` The seat was
   wrong. Folding it was still the correct procedure at the time — an unverifiable quote
   may not carry a fence — but the quote is now verifiable and is restored to G14.
2. `r2-citation-1` held the action set was eight, adding `search` and `submit`. README
   line 149 ends: `Actions: click, type, select a native dropdown, scroll, back, done.` —
   six. A grep of the installed `dist` found only the prefixes `type_` and `select_` and
   no `submit` anywhere, which also refutes `r3-citation-1`'s `submit_eN` example. The
   `_e\d+$` strip is kept because the suffix pattern is real on `type_` and `select_`;
   the `submit` kind is dropped from G14 because no such action exists.
3. Three quotes the plan already carried are confirmed verbatim: lines 157 (`Jev never
   generates text`), 181 (`buried a target article eight results pages deep`) and 196
   (`OPENROUTER_API_KEY … Powers both the Jev judgments … and, optionally, the typing
   model`). G4 now cites 157 and 181 by line.

No fold is reversed. The round 2-4 folds that removed the plan's *dependence* on these
details — deriving the tool list from the trace rather than fixing it, fencing on the
click rather than on a named action — remain the more robust design and stand.

**New defect found by the same measurement, not raised by any seat.** README lines
170-172 and 200 document `JEV_BROWSER_TYPE_MODEL`, `JEV_BROWSER_TYPE_PROVIDER`,
`JEV_BROWSER_TYPE_BASE_URL` and `JEV_BROWSER_TYPE_API_KEY` — a second model's provider
triple and its own key. None were in `STRIP_KEYS`. All four are added, and Phase 1's
validation now plants `JEV_BROWSER_TYPE_API_KEY` among the keys it proves are stripped.
This is a G1 hole the nine-round audit did not find, and it was found only by opening the
file the audit could not open.

## The chatgpt route, reopened by measurement (2026-09-23)

The `outside` seat was recorded above as a hole: `ask.py status` reported the ChatGPT
desktop app unreachable on CDP port 9334. Re-measured today, the cause was narrower than
recorded — the app was running *without* a debug port, and `ask.py` refuses to quit it
("this script never kills the app for you").

`ask.py:138-139` carries a measurement the hole's record did not account for: "The new
profile starts signed in anyway, because the ChatGPT session is not kept in the Chromium
profile (measured 2026-09-19)." A second instance therefore costs the owner nothing.
Started on port 9335 with profile `~/Library/Caches/chatgpt-app/instance-9335` (9336-9339
are `MANAGED_PORTS`, the script's own pool, and were avoided). Status: `alive true,
window true, composer true, login false, model "5.6 高"`. The route is live.

This unblocks two separate things, which must not be conflated:
1. The `outside` seat of the audit's second wave, which grill-plan mandates and which the
   trail records as never run. Sanctioned already; not yet run.
2. A **new, unsettled design** the owner raised the same day (said, verbatim):
   「間違いないのは先にchatgpt走らせて雑にインプットすることな気がするな..」

## OPEN frame doubt: web-chatgpt as wave 00 (raised 2026-09-23, NOT settled)

Measured first: of the 24 rows, **all 14 `active` rows are query-dependent** — every one
carries `<q>` or `<terms>` in its `send-shape.template`, or phrases the same dependency in
prose (`web-chatgpt`, `shelf`). The only query-independent rows are the 4 `partner` chase
rows, and those are already second-wave by construction, consuming pointer URLs. So the
registry offers **no ordering to exploit**: there is no query-independent discovery row to
put first. Vocabulary never flows back; only URLs do.

The owner's proposal is to make `web-chatgpt` the first wave — a rough input to its own
search layer, yielding vocabulary and pointers that enrich the 14 jev rows' queries in
wave 01 (`run.py queries --wave 1` is the existing injection point; `queries` refuses
wave < 1, so wave 01 is exactly where enriched queries belong). `shelf` runs in the same
wave at zero cost. This is a better fit than the planner's `index-url` alternative: the
binding property is not query-*independence* but robustness to a vague query, and
`web-chatgpt` is already `pointer-only: true` — declared to yield leads it does not adopt.

**Why this is not the planner's to settle.** G15 currently requires that no `active` or
`partner` row carry bind `chatgpt` when Phase 7 ends. G15 is the planner's generalisation
from the outcome slot; the owner's `out_of_scope` names **codex and grok**, not chatgpt.
Reopening it is a frame line and belongs to the owner. Asked; unanswered as of this entry.

If it is granted, two conditions must enter the plan with it:
- **G13 boundary.** ChatGPT output may become a *query* and a *URL to visit*, and may
  never become a `claim`, `why`, `master.shipped` or a date. Those stay jev-selected spans
  of pages jev actually loaded. Mechanically checkable.
- **Per-run outward send.** Wave 00 puts the run's question to OpenAI on every run, making
  a second vendor a standing participant. No key is used, so G1's reading holds
  (app automation, not a contracted endpoint), but the frequency is per-run, not one-off.

## Logged-out X and Reddit, measured (2026-09-23)

The trail recorded this as unmeasured. Measured today with the installed
`jev-browser@0.4.1`, `--no-typing`, no login, read-only task sentence. Five probes:

| target | url | result |
|---|---|---|
| X search | `x.com/search?q=…&f=live` | redirect to `/i/jf/onboarding/web?…&mode=login`; body is the login chooser ("See what's happening / Continue with phone / …"), 611 chars, **zero post content** |
| X profile | `x.com/OpenAI` | URL reached, `true_length` 0, `max_steps` with no content |
| Reddit search | `www.reddit.com/search/?q=…` | `page.evaluate: Execution context was destroyed, most likely because of a navigation` |
| Reddit search | `old.reddit.com/search?q=…` | redirect to `/login/?reason=lor2`; body is **"You've been blocked by network security."**, 143 chars |
| Subreddit | `www.reddit.com/r/LocalLLaMA/` | same navigation-destroyed error |

Total cost of all five: about **$0.00014** (`jev_calls` 1-2 each). The cheapness premise
of the whole design is confirmed by measurement, not by the price list alone.

Two conclusions, kept apart because they have different remedies:
1. **X is a login wall.** The body returned *is* the login form. An authenticated session
   would plausibly fix it.
2. **Reddit is a network-level block, not only a login wall** — "blocked by network
   security" is served before any login state is consulted. **Logging in may not fix
   Reddit**, and the plan must not assume it does.

This escalates to the frame, as anticipated: `community-x` and `community-reddit` are
`active` rows that bind `jev` cannot reach logged out. Either `out_of_scope`'s
「ログインや投稿など状態を変えるボタン操作」 is amended, or both rows become `stub` and their
content is reached indirectly through G16's wave 00 plus the existing chase rows.
Owner asked 2026-09-23 (said: 「X と Redditはログイン状態でやりましょうか.」); not settled.

Note also measured today: the owner renamed the key in `~/.zshenv` — `TYPESAFE_API_KEY`
is now set (107 chars) and `JEV_API_KEY` is gone. G3's dual-name mapping is unchanged and
now resolves on its first name; the fallback stays for a machine that has the other.

## Session reuse is impossible in 0.4.1, and what follows (2026-09-23)

Measured at source, `dist/navigate.js:260-263`:

    browser = await chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" });
    const context = await browser.newContext({
        viewport: { width: 1024, height: 640 },
        ...(options.recordDir ? { recordVideo: { dir: options.recordDir } } : {}),
    });

No `storageState`, no `userDataDir`, no persistent context, no `connectOverCDP`;
`NavigateOptions` has no passthrough. Every run is a fresh anonymous browser.

This killed the reading of the owner's request that the planner had formed. "Log in"
would have meant logging in **once per worker run** — parallel, headless, machine-speed,
same account — which is the canonical automation signature, with an OTP demanded each
time. Suspension would be the expected outcome, and it is not git-revertable.

The owner's words were 「ログイン**状態**でやりましょうか」 — the *state*, not the act. The
planner had turned a state into an action. Reading it correctly gives G17: a worker may
arrive authenticated and may never authenticate. `out_of_scope` needs **no amendment**,
and no credential enters any process this plan starts. The precedent was already in this
session: the ChatGPT route on port 9335 is a signed-in session being *used*.

G18 records the two-line change that makes it possible and where it is made. An attempt
to patch the global `node_modules` in place was **refused by this machine's auto-mode
guard as [Security Weaken]**. The refusal was correct and was not worked around; it also
pointed at the better design, which is a tracked clone of an MIT repo (the frame permits
`git clone`) carrying a reviewable diff, rather than an invisible mutation of an installed
package. Note also that patching is execution, not planning: this stage's deliverable is
the plan, and the step belongs in Phase 1 for an executor to run.

G19 separates the two SNS rows, on the measurement that they fail differently, and records
that **both lost their date operator to G1 regardless of access** — `community-x`'s ran
through the grok x_* tools, `community-reddit`'s through arctic-shift. That was not
previously in the trail and no seat raised it.

## Convergence status after 2026-09-23

The audit converged at round 9 and `rounds.py count` exits 0 against the draft as it stood
then. The draft has since gained G16-G19 and substantive rewrites of G4, G13, G14, G15 and
`STRIP_KEYS`, plus pending phase-level work (Phase 2's row fields and wave assignment,
Phase 4's wave-00 step, Phase 7's wave ordering, Phase 8's mode recording). **The
convergence no longer covers the current draft.** A generation re-run scoped to the diff
is owed before the plan is presented as converged, and the `outside` seat — recorded as
never run, and now unblocked on port 9335 — should be added to it.

## Phase-level work for G16-G19 (2026-09-23)

Written: **Phase 2** — row fields `wave` and `storage-state`; `web-chatgpt` restored to
`active` wave 0, reversing the earlier "becomes a stub" line; `community-x` given its
`since:`/`until:` `query-url` and state path; `community-reddit` demoted to `stub`;
acceptance and validation extended to check all of it mechanically. **Phase 4** —
`--storage-state` threaded into the list and candidate calls with the value redacted in
`log_call`; step 2b, the auth-expired check, which ends a row with `docs: []` and never
escalates. **Phase 7** — `jevterms.py`, the wave 0 to wave 1 lift; `dispatch.py` keeps its
`chatgpt` branch reachable; wave order expressed entirely through the rows' `wave` field
and the existing `run.py queries --wave 1`, so no new wave machinery is written.
**Phase 8** — a `mode` row recording which degradations the run took, so a win without
wave 0 reads differently from a win with it.

**One interface defect found by self-audit before any seat saw it.** The first draft of
`jevterms.py` specified only "items", which would have died at the boundary.
`cmd_queries` (`run.py:1126-1142`, read today) requires `wave` to equal the `--wave`
argument, requires `shared`, `per-class` **and** `focus` together, and **rejects** `site`,
`probe-sites` and `since` — dying `QUERIES-WAVE`, `QUERIES-SHAPE`, `SITE-FROM-NEXT` and
`SINCE-FROM-QUESTION` respectively. Wave 00's own `queries.json` on disk carries all three
of the rejected keys (`run.py:1106-1116`), so the obvious implementation — read wave 00,
add terms, write it back — dies immediately. The exact output object is now in the plan.

Also corrected in Phase 4: the `tools_list` prose still used `submit_e7` as its worked
example of an element suffix. There is no `submit` action in this package; the only
suffixed prefixes a `dist` grep finds are `type_` and `select_`.

## Owner-blocked before execution

Two X facts cannot be measured by this session and gate G17/G19:
1. that `since:`/`until:` still filter inside an authenticated X session;
2. that a storage state replayed into a fresh headless context is accepted rather than
   challenged as a new device — the harder of the two, and the one that decides whether
   G17's shape works at all.

Neither is reachable without the owner logging in. Both are recorded in G19 as
"verified first", before any other X work and before any account risk is taken.

## The X date window: eyeballed, then mechanized (2026-09-23)

The owner opened `x.com/search?q=AI+since:2026-09-01+until:2026-09-10&f=live` in their own
signed-in browser and reported 「まあ日付的には収まってそうだ」 — a hedge, and correctly so.
That is a useful signal and it is **not** a measurement; G19 says this is verified before
any other X work, and a screen read does not meet the standard the rest of the plan holds.

Phase 2's `measure.py` now decides it, with a test that carries **no threshold and parses
no dates**: the same query is run against two windows that do not overlap in time, and the
candidate URL sets are compared after `canon.key`. A post has one publication date, so an
honoured window cannot place the same post in both sets — a non-empty intersection is
proof the operator was ignored. Promoted or pinned content is the one honest way to appear
twice, so the pair runs twice and only a double intersection is the verdict
`window-ignored`. That verdict does not stub the row: it strips the window from the
template and falls back to filtering on the worker's own `published` date, which is where
every undated route already lands.

Still owner-blocked, and the heavier of the two: whether a storage state replayed into a
fresh headless context is accepted by X or challenged as a new device. G17's whole shape
depends on it.

## Round 10 — 18 findings, all folded, one hole

`seats-rounds exsource-jev-a41e491b round 10: 18 findings but holes ['outside'] — a hole
is not zero. DO NOT STOP` (coldread=3, assumption=6, attacker=5, citation=4; `outside`
returned prose and no JSON object, so it landed as a hole, not a zero).

The generation found four real defects and one of my own false citations. Every finding
was folded; none was refuted and none went to the owner.

**The three-wave contract did not exist.** Four seats hit the same line from four angles,
and `run.py`, read again on 2026-09-24, agreed with all of them: `cmd_wave` hardcodes
`wanted = {"shelf"}` for wave 0 (`:1272-1273`), so `web-chatgpt` would have been skipped
as `wave-0-shelf-only`; it `continue`s every `partner` before `to_dispatch` (`:1283-1284`)
and then chases them inside the same call (`:1467-1490`), so a "wave 02 = the partners"
would have dispatched nothing. G16's claim that "no new wave machinery is written" was
false in both directions. G16 is now two dispatched waves plus the chase exsource already
runs, the `wave` field is `0|1`, and Phase 7 names the single substituted line —
`wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}`, whose `or`
branch is what leaves Phase 8's legacy table behaving exactly as it does today.

**G13's enforcement was the wrong mechanism.** G13 said wave 00 is kept out of the shelf
because every wave-00 document carries `needs-chase: true`. `cmd_adopt` (`run.py:2212`
onward) filters on `grade in AB` and never reads that key. The real fence is not calling
`adopt --wave 00` at all, which Phase 8 was doing on both sides. Removed from both, and
backed by a fourth gate check, `wave0_unadopted`, which BLOCKs when any row of the run
carries `wave == 0`. A census of the live shelf the same day makes it a check the shelf
already passes: 734 rows at wave 1, 201 at 2, 102 at 3, 35 at 4, 13 at 5, 9 at 6, 304 at
`null`, and none at 0.

**Phase 1 installed the package G18 says not to install.** `npm i -g
@jkudish/jev-browser@0.4.1` would have put the unpatched binary on `PATH` while Phase 4
appended `--storage-state` to every `community-x` call. Phase 1 now clones, patches,
builds and `npm i -g .` from `~/.local/src/jev-browser`, and `jevenv.preflight()` gained
`jev_browser_accepts_storage_state()` so a stock install cannot reach `PHASE1-PASS`.
`measure.py` gained the flag too, or `community-x` would have measured `login-wall` on a
wall G17 has already answered.

**The lift was created and never run.** `jevterms.py` appeared in Phase 7's Targets and in
no command. Phase 7's pytest line now includes `test_jevterms.py`, and its smoke runs
`write-queries` into a base file, `jevterms.py` over it, and asserts `LIFT-OK` (the
candidate's `shared` begins with the base items, length at most 3×) and `WAVE0-OK`
(`web-chatgpt` is in wave 00's dispatch dir and not skipped `wave-0-shelf-only`). Phase 8's
`run_side` gained a `lift|nolift` argument: both sides start from the same
`write-queries` output, only the candidate runs the lift over it. The old sentence
promising "byte-identical queries" on both sides was withdrawn — giving the baseline the
lift would measure the lift twice and the route not at all, and withholding it from the
candidate would measure a configuration this plan does not ship.

**Two citations of mine were false, and the second corrects a correction.** `dist`
contains three element-suffixed actions, not two: `dist/navigate.js:342` matches
``click_${e.id}`` alongside `type_` and `select_`. And `--password-file` is **not** a flag
of the shipped CLI. `dist/cli.js`'s argument loop has `--format`, `--max-chars`,
`--max-steps`, `--max-seconds`, `--no-typing`, `--screenshot`, `--no-screenshot`,
`--record` and `--help`, and nothing imports `password.js`; the only occurrence of the
flag name in all of `dist` is inside an error string at `password.js:125`. Earlier in this
audit I told the citation seat it was wrong about passwords on the strength of README:187,
then reversed myself on the strength of `password.js` existing. Both readings were sloppy:
the file ships, and it is unreachable. G14 now says exactly that, and keeps its three
fences anyway, because a later version may wire the facility up.

The `outside` seat is a hole, not a zero. Its round-10 brief carried nine claims and the
app answered with a sentence of preamble and no JSON. Per seats' rule for a hole, the
brief was shrunk rather than re-sent at the same weight: two claims only — Playwright
`storageState` replayed into a fresh headless context on x.com, and whether `since:`/
`until:` still filter inside a logged-in `f=live` search — with the output shape stated
first and last and the first character of the reply pinned to `{`. Round 11 carries it.

## Round 11 — 10 findings, all folded, one hole

```
seats-rounds exsource-jev-a41e491b round 11: 10 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
run r11   mode judgment   seats 4/5   holes outside#4
subjects 2 distinct | refuted 0  interpretive 0  malformed 3  unverifiable 1
cost partial: 4/5 instrumented $10.49 | input_tokens max 134k (citation#3) cliff no
```

Eighteen down to ten, and nothing the panel claimed was false: `refuted (none)`. Every
one of the ten was a defect introduced by round 10's own fixes or missed by them, which is
what a diff-scoped generation is for.

**Three seats on one line (r11-coldread-0, r11-assumption-1, r11-citation-0).** Round 10's
E4 wrote the wave-0 filter two ways: G16's narrative gave the bare comprehension, Phase 7's
Produce block gave it with `or {"shelf"}`. Phase 7's *Targets* then told the executor to
install "the `wave`-field read G16 spells out" — the wrong one of the two. On
`sources.legacy.json`, where no row carries a `wave` field, that comprehension is empty,
so Phase 8's baseline would have dispatched nothing at all on wave 0, `shelf` included,
and the comparison's control arm would have been silently broken. G16 now carries the
literal with the arm, states in words that the empty set is what the arm restores, and
Targets names the arm as part of the line.

**r11-attacker-1 / r11-citation-2 — the `--help` probe could not have passed.** G18's
two-edit recipe added `case "--storage-state"` to `parseArgs` and nothing else, while
`jevenv.jev_browser_accepts_storage_state()` decides by reading `jev-browser run --help`.
Measured 2026-09-24: `HELP` is a static template literal at `dist/cli.js:47-65` that
`runCli` prints verbatim at `:69`, listing flags independently of the argument switch. A
faithful patch would therefore have failed Phase 1's FENCE with `storage_state=ABSENT`
and no way to see why. The recipe is now three edits — parser case, HELP line, and
`navigate.ts` — and the two cited `cli.js` line numbers were corrected (`:72`
rest-destructures into `navigateArgs`, `:77-78` spreads it into `navigate`).

**r11-assumption-0 — chase would have fired inside wave 00.** `chase_prep` iterates
`to_dispatch` (`run.py:1397`) and skips a row only for a missing `chase` or an
`effective_bind` of `local`. Wave 0 never chases today only because its single row,
`shelf`, is `bind: local`. `web-chatgpt` is `bind: chatgpt`, `chase: web-chase`,
`pointer-only: true`, so admitting it to wave 0 would have fired up to twenty chase
workers per run into a `new.json` G13 never adopts — a whole wave's worker budget spent on
material nothing reads. Phase 7 now makes `if wave_n == 0: continue` the first statement
of that loop. The lift is unaffected: `jevterms.py` reads wave 00's `new.json` string
fields and `dispatch/web-chatgpt.json`, both written before any chase runs.

**r11-assumption-2 — the skill still told its reader to adopt wave 00.** Phase 7 rewrote
only SKILL.md step 3's `claim:` clause and left step 2's "Wave 00 dispatches shelf only"
and step 5's unconditional `run.py adopt --wave NN`. G13's whole fence is not calling
adopt on wave 00, so an executor who read the skill rather than this plan would have
walked straight into the `wave0_unadopted` BLOCK. Both clauses now have replacement text,
and the Phase 7 smoke greps for the new wording and for the absence of the old.

**r11-attacker-0 — the fourth check had no planted negative.** Round 10 added
`wave0_unadopted` to the PASS-by-name loop and left three negatives below it, so an
always-PASS stub of the new check still reached `PHASE7-PASS`. Added `NEG3`: set one
adopted row's `wave` to 0 in the throwaway shelf copy and require `BLOCK`, paired with an
assertion that the unplanted run still PASSes, so the check can neither be stubbed nor
BLOCK everything. All "three" counts in the phase became four.

**r11-citation-1 — a round-10 fix applied in one place only.** E2 corrected the Phase 4
sentence to the three element-suffixed actions and left G14 still saying "only the action
prefixes `type_` and `select_`". G14 now quotes `dist/navigate.js:342` directly.

**r11-citation-3 — `--base` named the wrong file.** The interface line called it
"`<wave 00 queries.json>`", but that file is the raw question plus `site`/`since`
(`run.py:1106-1116`); both the Phase 7 smoke and Phase 8's `run_side` pass the wave-01
file `runhelp.py write-queries` writes, which is what makes the lift an additive prefix.

**The `outside` seat is still a hole, and the cause was mine.** Round 10 it returned
prose; round 11 it returned JSON that `_missing_required` rejected for lacking `findings`.
The brief was asking for a shape seats deleted: `dispatch.py`'s comment on `_ASSERTION`
reads "`claim` and `evidence` are gone — asking whether evidence supports a claim is the
undecidable question v2 exists to stop asking", and the brief asked for exactly
`claim_id` / `verdict` / `evidence`. Meanwhile `build_prompt` appends the authoritative
`FINDINGS_SCHEMA` after the brief, so the app was handed two competing shapes. Round 12's
brief carries one claim, not two — the storage-state replay, the heavier of the pair — in
the real `{assertion, significance, kind}` shape with `assertion.type: "url_resolves"`, and
says outright that the appended schema wins where the two differ. `{"findings": []}` is
named as a first-class answer so "public evidence does not settle it" costs the seat
nothing.

## Round 12 — 5 findings, all folded, no holes

```
seats-rounds exsource-jev-a41e491b round 12: 5 findings (coldread=0, assumption=0,
attacker=2, citation=3, outside=0), 5 without disposition — NOT ZERO. DO NOT STOP
run r12   mode judgment   seats 5/5   holes none
subjects 2 distinct | refuted 0  interpretive 0  malformed 3  unverifiable 0
cost partial: 4/5 instrumented $6.24 | input_tokens max 47k (assumption#1) cliff no
```

The first round with **no hole**: all five seats landed, `outside` included. `refuted 0`
again — nothing the panel claimed was false. Findings 10 → 5, and both zero-seats
(`coldread`, `assumption`) went quiet on a diff they had already worked twice.

`outside` returned `{"findings": []}` — a parseable, first-class answer this time. The
round-11 hole was a schema mismatch of this session's own making (a v1 `claim`/`verdict`/
`evidence` shape asked for while `build_prompt` appended the authoritative v2
`FINDINGS_SCHEMA` below it); the rewritten one-claim brief in the real
`{assertion, significance, kind}` / `url_resolves` shape parsed on the first try. The
empty answer means the storage-state replay question is **not settled by public
evidence**, which the brief named as a valid outcome. That leaves G17/G19 resting on an
external fact no seat could confirm — an owner-level item for the final review, not a
plan defect.

All five findings were defects round 11's own fixes introduced or left standing. Both of
round 11's new `run.py` lines had unfinished consequences, and the citation seat caught
all three remaining stale citations.

**`main_unread` clause 1 would have BLOCKed every run this plan produces**
(r12-attacker-0). The clause capped `why` at 200 characters over `waves/*/new.json`
without asking what produced the doc. The ceiling is Phase 3's `compose_why`; no legacy
worker was ever held to it. Measured on the live shelf 2026-09-24: `web-chatgpt`
documents carry `why` of **336 to 1030 characters**, and wave 00's own documents in
`r-20260909-agent-memory-staleness` reach 506. Unscoped, the arm BLOCKs both the wave 00
G16 just started dispatching **and** the whole of Phase 8's grok baseline — a gate failing
on material main never touched. Clause 1 is now two arms: the `body`/`text` arm stays
universal (a body on a wave doc is a read however it arrived), the `why` arm fires only on
docs carrying a `jev` key, by the `SKIP non-jev` rule `sources_fetchable` already states —
and that sentence, which named only clauses 2 and 3, now names clause 1's `why` arm too.

**The smoke proved dispatch and not suppression** (r12-attacker-1). `WAVE0-OK` asserted
that `web-chatgpt` reached wave 00's dispatch dir. It said nothing about the second
`run.py` line, so a patch that changed `wanted` and skipped `chase_prep`'s
`if wave_n == 0: continue` printed `WAVE0-OK` while wave 00 fired up to twenty
`web-chase` workers — exactly the cost that second line exists to avoid. The block now
globs the wave's dispatch dir for `web-chase.*` (the shared chase's per-source file names,
SKILL.md line 109) and requires it empty; `web-chatgpt` is `pointer-only`, so without the
`continue` that glob is never empty.

**`new.json` is written after the chase, not before it** (r12-citation-0). G16 read
"`jevterms.py` reads wave 00's `new.json` fields and `dispatch/web-chatgpt.json`, both of
which are written before any chase runs, so the lift is identical with the chase off."
`cmd_wave` writes `new.json` at `run.py:1673`, **after** the chase merge at 1485-1556 —
false on both halves. Rewritten to the honest form: with the chase suppressed, wave 00's
`new.json` holds the pointer documents **unreplaced** — titles, urls, `why` lines — and
those are what the lift reads; a chased terminal body adds nothing to a term lift and
would land in the same `new.json` G13 never adopts. The claim is now "not identical to a
chased wave 00; it is the lift this plan wants."

**Two SKILL.md line numbers were off by one, onto a line this same block already edits**
(r12-citation-1). "Wave 00 dispatches shelf only" is line **109** (step 2), not 110. Line
110 is step 3 — the `claim:`-line edit two bullets above — and it also contains the phrase
"wave 00 is the shelf-only wave", so an executor sent to 110 for the dispatch sentence
edits the rank paragraph and leaves step 2 intact. Step 5 is line **112**, not 113. Both
corrected, and the step-2 bullet now says outright that 110 is step 3 and why the
collision matters.

**The `--base` interface still named two files** (r12-citation-2). Round 11's
r11-citation-3 fold moved `--base` to `runhelp.py write-queries --wave 01`'s output, but
the Phase 4 sentence still treated `waves/00/queries.json` as `--base`. Replaced: `--base`
is **not** wave 00's `queries.json` — that file carries `site`, `probe-sites` and `since`
(`run.py:1106-1116`) and is never passed; jevterms reaches wave 00 only through
`--wave0`, and only for its documents. `--base` is the wave-01 file, whose shape omits
all three by construction, so `cmd_queries`' three rejections cannot fire on a file this
pipeline produced.

Plan 1,937 → 1,983 lines. Placeholder scan clean. Round 13 re-dispatches the same five
seats on this diff.

## Round 13 — 4 findings, all folded, no holes

```
seats-rounds exsource-jev-a41e491b round 13: 4 findings (coldread=0, assumption=1,
attacker=1, citation=2, outside=0), 4 without disposition — NOT ZERO. DO NOT STOP
run r13   mode judgment   seats 5/5   holes none
subjects 2 distinct | refuted 0  interpretive 0  malformed 1  unverifiable 1
cost partial: 4/5 instrumented $6.52 | input_tokens max 160k (citation#3) cliff no
```

Second round with no hole. 5 → 4, `refuted 0` again, `outside` empty again — the
storage-state question is still not settled by public evidence and stays an owner item.
Four findings, **three distinct defects**, and all three are consequences of round 12's own
fixes: the pattern of the last four rounds, and the reason a diff-scoped generation earns
its cost.

**The fix landed in one place and the plan now contradicted itself** (r13-assumption-0 and
r13-citation-0, found independently by two seats on the same line). The r12-citation-0
rewrite corrected G16 but left Phase 7's Produce block carrying the dropped sentence
verbatim: G16 said `new.json` is written at `run.py:1673` after the chase merge, Phase 7
still told the executor `jevterms.py` reads only fields written before the chase. An
executor who reads Phase 7 alone either stops on the contradiction or goes looking for the
pre-chase snapshot that does not exist — by saving `candidates` inside `cmd_wave`, which
the very next paragraph forbids. Replaced with the accurate statement, and the wrong
remedy is now named and closed in the text ("no snapshot of `candidates` inside
`cmd_wave`").

**The new chase-suppression arm passed vacuously on G16's own failure path**
(r13-attacker-0). `chase_prep` skips a row whose `rec` is not `ok: true`
(`run.py:1403-1405`) **before** it writes any `web-chase.*` file, while a hole still writes
`dispatch/web-chatgpt.json`. So when the ChatGPT app is down — G16's own `alive false`
path — both of round 12's arms pass with the `if wave_n == 0: continue` absent:
`web-chatgpt` is in `disp` because the hole wrote a record, and `chased` is empty because
the dispatch failed, not because the line was installed. The block now also requires
`dispatch/web-chatgpt.json` to carry `ok: true`, which stands on its own footing as well:
a wave-00 hole leaves `jevterms.py` with no material, so it is a smoke failure rather than
a silent pass. `WAVE0-FAIL` prints `ok=` too.

**"Adds nothing to that lift" was this session's own overstatement** (r13-citation-1),
introduced by the r12-citation-0 fix. `jevterms.py` cuts terms from title, url and `why`,
and the chase merge at `run.py:1549-1556` replaces the pointer with the chase document —
so a chased wave 00 would feed the terminal page's title, url and `why` into the same cut
and yield **different** terms, not nothing. The paragraph even contradicted itself two
lines later by saying the lift is not identical. Rewritten to the real argument, which is
price against purpose rather than emptiness: wave 00 is a lead wave whose documents G13
never adopts, so buying a second set of terms with up to twenty chase workers spends a
whole wave's worker budget on material only `jevterms.py` will ever open; the terminal
pages are reached in wave 01 by the sources that own them, where their documents can be
adopted.

Plan 1,983 → 2,002 lines. Placeholder scan clean. Round 14 re-dispatches the same five
seats on this diff.

## Round 14 — 0 findings from every repo seat, one hole

```
seats-rounds exsource-jev-a41e491b round 14: 0 findings but holes ['outside'] — a hole
is not zero. DO NOT STOP
run r14   mode judgment   seats 4/5   holes outside#4
subjects 0 distinct | refuted 0  interpretive 0  malformed 0  unverifiable 0
cost partial: 4/5 instrumented $3.57 | input_tokens max 15k (citation#3) cliff no
```

**All four repo seats returned zero on the same round for the first time**: `coldread`,
`assumption`, `attacker` and `citation`, each resumed in its own session and shown only
round 13's diff. Nothing was folded and nothing refuted, because nothing was found.
Convergence is blocked by one thing only, and it is not the plan.

`outside` is a hole again, and for a third distinct reason — the first two were mine, this
one is a line break. The seat **answered**, with a real finding on the storage-state
question, and the reply was discarded unparsed because it contained a literal newline
inside a JSON string:

```
{"findings":[{"assertion":{"type":"url_resolves","url":"
https://clawhub.ai/zhanghanjun2/skills/x-twitter-browser","expect_contains":"Users log in
once via a visible browser window. The session is saved and reused for all subsequent
headless operations."},"significance":"This current X-specific Playwright workflow says …
```

A newline inside a string is invalid JSON, so `extract_payload` found no object. The
remedy is not to shrink the brief — the brief's weight was not the problem and its scope
produced exactly the kind of row this seat exists for. One formatting block was added
instead, naming the failure: never break a line inside a string value, a URL starts right
after its opening quote, `expect_contains` is one short literal span with no break in it.
Brief 2,042 → 2,611 characters.

The row itself is **not** recorded as evidence and is not folded into the plan. It never
landed, `verify.py` never fetched the page, and a `url_resolves` assertion is worth
nothing until it does. It is noted here only so the next round is read with the right
expectation: the storage-state question may be about to settle, and if that page says
what the seat quotes, it settles in G17's favour — the design already in the plan.

Plan unchanged at 2,002 lines. Round 15 re-dispatches all five seats; the four repo seats
carry an empty diff and are expected to return zero again.

## Round 15 — 0 findings, three holes, and the deadlock they expose

```
seats-rounds exsource-jev-a41e491b round 15: 0 findings but holes
['assumption', 'attacker', 'citation'] — a hole is not zero. DO NOT STOP
run r15   mode judgment   seats 2/5   holes assumption#1, attacker#2, citation#3
cost partial: 4/5 instrumented $1.40 | input_tokens max 4k (citation#3) cliff no
```

The failure inverted. `outside` landed clean — `{"findings": []}` on the first try after
the formatting block, so that hole is closed and the parse path is proven. Three grok
seats became holes instead, all with the same new error:

```
single-turn reply from a tooled seat (num_turns=1): worker answered without looking
```

The cause is structural and visible in the brief `rounds.py` built. The plan did not change
between rounds 14 and 15 — round 14 found nothing to fold — so the resume brief's diff
section read, verbatim:

```
--- plan diff ---
(no change to the plan since your last read)
```

A brief that says nothing changed invites the one-turn answer `grok.py:402-410` refuses.
`coldread` opened the plan anyway and returned an earned zero; the other three answered
from memory and were correctly counted as holes. **The guard is right.** An unlooked zero
is not evidence, and the whole audit rests on that distinction.

This is a deadlock, not a defect: `--resume` on an unchanged plan reproduces the same empty
diff and the same three holes every round, and re-sending an identical brief to the same
runtime is the one remedy the loop forbids. The form has to change.

Round 16 runs `--fresh`: base brief plus compacted history, a new process per seat that
must re-read the current plan to answer at all, so a zero from it is earned by looking. It
costs roughly one generation more than a resumed round ($1.40 resumed, against $6.24 and
$6.52 for rounds 12 and 13), and it is the form that closes these three holes rather than
repeating them.

Worth recording for the final review: **every one of the five seats has already returned an
earned zero against this exact plan text.** `assumption`, `attacker` and `citation` did so
in round 14 on round 13's real diff, and the plan has not changed since; `coldread` did so
in rounds 14 and 15; `outside` did so in round 15. What is missing is not agreement but a
single round carrying all five at once, which is what the mechanical gate counts and what
round 16 is for.

Plan unchanged at 2,002 lines.

## Round 16 — the fresh full read: 15 findings, all folded, one hole

```
seats-rounds exsource-jev-a41e491b round 16: 15 findings but holes ['outside'] — a hole
is not zero. DO NOT STOP
run r16   mode judgment   seats 4/5   holes outside#4
subjects 2 distinct | refuted 0  interpretive 0  malformed 0  unverifiable 11
cost partial: 4/5 instrumented $23.27 | input_tokens max 411k (citation#3) cliff unknown
```

`--fresh` closed the three holes and did far more than that: four seats reading the whole
2,002-line plan from a blank session found **fifteen** findings where the resumed sessions
found none. `refuted 0` again — nothing claimed was false. The round cost $23.27 against
$1.40 for the resumed round it replaced, and it was worth every dollar: two of the
fifteen are done_criteria gaps that eight rounds of diff-scoped review never saw, because
a diff-scoped seat only ever looks at what moved.

**Two of the owner's three named metrics were never measured** (r16-coldread-0). The frame's
slot (4) names 採用行数, 一次成果物への到達率 and claimが具体的事実を含む率. Phase 8 gated
the third (metric 5) and neither of the first two: metric 1 is a ratio that can rise while
the adopted count falls, and metric 3 is body coverage, not primary-artefact reach.
`COMPARE PASS` could have fired with both of the owner's first two metrics **worse than the
baseline**. Added metric 8 (adopted rows, the plain count from `rows_for_run`) and metric 9
(primary-artefact reach: share of adopted rows whose canon key starts `gh:`/`hf:` or whose
`master.shipped` is non-empty), both gated above baseline. The verdict sentence now names
which three metrics are the done criteria's own. Table seven rows → nine.

**The comparison was run on a different question from the one the frame names**
(r16-coldread-1). done_criteria names `r-20260917-attack-guards` and 同じ問い; Phase 8
hardcoded `Q="jev typed decision model adoption"` and `--since 2026-06-01` against that
run's `2025-09-17`. `Q` and `SINCE` are now **read** from that run's `question.json`, so a
paraphrase cannot creep in. The plan's reason for a fresh same-week baseline stands (a run
from another week saw a different web), so the owner's named run is added as
`compare.py --historical`: a third, **ungated** column labelled with its own date and class
list, since it ran fourteen classes against this comparison's three. Both readings are now
served. **Whether the gated baseline should instead be that historical run is an owner
question and is on the final-review list.**

**done_criteria (1) was asserted only on a fixture** (r16-coldread-2). The merge of two
documents sharing neither a link nor a source is the thing the frame exists for, and the
full run could pass every gate without ever demonstrating it. Phase 8 now carries a
`MERGEPROOF` block over the candidate run's `merge.json` docs, piped into `grep -q`: for
each survivor's `merged-from` entry it requires a folded doc that is neither canon-key
linked in either direction (`terminal-url` or `origin-key`) nor from the same source row.

**`merge.cluster` was to be called on the wrong side of the chase** (r16-assumption-1 and
r16-citation-0, two seats on one line). `_run_chase_jobs` is at `run.py:1485`, 1484 is
`chase_job_preps.append(prep)`, and the pointer-replacement loop runs 1488-1556. A call at
1484 clusters unchased pointers and the replacement then overwrites the result — Phase 6's
whole job done on documents that are about to be thrown away. The insertion point is now
the statement after `candidates = replaced` (1556), and must precede the keying loop at
1617.

**The merge keys would have died at the wave boundary** (r16-assumption-4). `run.py:1617-1631`
copies a fixed key set and drops the rest, and `merge.cluster` now runs upstream of it.
`merged-from`, `merged-into` and `merge-evidence` were absent from the widening list, so
`new.json` would carry no merge record at all: metric 2 reads an empty field and every
folded doc reappears in the ranked list as a survivor. Eight keys, not five.

**`merge.json` had two shapes and no rule** (r16-assumption-2, -3). `merge.cluster` returns
clustered **docs**; `merge.json` was declared a cluster **report**; Phase 7 was told to
write `cluster()`'s "report"; Phase 8 metric 2 reads `merged-from`, which lives on the docs.
Resolved by naming both and their consumers: a declared producer `merge.report(clustered)`
for the human side, and `merge.json` is `{"clusters": …, "docs": …}` with the plan stating
that `merge.py` and humans read `clusters` while Phase 8 reads `docs`.

**"The two sides' query files are byte-identical"** (r16-assumption-0) contradicted
`run_side`'s own `lift|nolift` argument two hundred lines below. An executor trusting the
Interfaces sentence ships identical query files and never exercises the jev lift — measuring
nothing the comparison exists to measure. Corrected: the **base** files are byte-identical,
the final wave-01 files are not and must not be.

Four more from `attacker`, each a validation that could be satisfied without the thing it
checks:
- **claim_substantive's negative passed an always-PASS stub** (r16-attacker-0): the grep
  looked only for the claim string. `BLOCK` and the key must now match on the same line,
  and a mirror fixture run `r-fixture-jev-ok` — claim carrying a version, a date and an
  artefact name — must PASS, so a constant BLOCK fails too.
- **zsh NOMATCH killed the guard it guards** (r16-attacker-1): `ls "$SHELF"/rows/"$SMOKE"-*.json
  2>/dev/null` aborts under `set -e` in zsh before `ls` runs, so the zero-adopt path never
  printed its `PHASE7-FAIL`. Replaced with `find -maxdepth 1 -name`, here and in the `cp`
  that had the same glob.
- **wave 00's docs can legitimately be empty** (r16-attacker-2): `url_dup_of_known`
  (`run.py:1655`) filters `new_docs`, so a shelf already holding web-chatgpt's hits leaves
  wave 00 empty on a dispatch `WAVE0-OK` correctly accepted. Both `main_unread` arms moved
  to wave 01 and now share **one** document: NEG1A pops `jev` and requires PASS, NEG1 puts
  it back on the same doc and requires BLOCK.
- **`run_side`'s stdout was contaminated** (r16-attacker-3): `write-order` (both waves),
  `write-queries` and `jevterms.py` were unredirected, so any line they print is captured
  into `$BASE`/`$CAND`. All four redirected, with the contract stated in a comment.
- **the report file was never opened** (r16-attacker-4): the command only grepped stdout for
  `COMPARE PASS`. Added `test -s` plus a metric-row count that must equal nine, and made
  `--out` absolute via `PLANDIR` with a guard — the relative `_dev/plan/...` resolved
  against whatever directory the executor happened to be in.

**A missing auth file was an unhandled stop** (r16-coldread-3). G17 has the owner produce
the storage-state file by hand, outside any run; Phase 2 passed `--storage-state` whenever
the field was non-null and said nothing about the file's absence, on which Playwright
throws. Added a `no-auth` verdict beside `login-wall`, with the distinction stated — a wall
is what x.com showed an anonymous session, `no-auth` is that the file does not exist yet,
and only the second has a one-line remedy, G17's own `npx playwright open --save-storage`.

`outside` is a hole for the fourth time and the **third distinct reason is the second one
again**: the same newline inside the URL string, despite round 15's formatting block. It
answered substantively both times — this round it named
`https://github.com/diagrid-labs/dapr-content-search/…` — and both answers were lost to a
line break. The block was written at the end of the brief, below the point where `build_prompt`
appends the output contract and schema; it has been moved to the **first words of the brief**,
the reply is now required to be a single line end to end, and the ask is cut to **one**
finding so the line stays short enough to survive. Neither lost row is recorded as evidence:
`verify.py` never fetched either page.

Plan 2,002 → 2,138 lines. Placeholder scan clean. All 15 folded, none refuted.

## Round 17 — 14 findings, all folded, one hole

```
seats-rounds exsource-jev-a41e491b round 17: 14 findings but holes ['outside'] — a hole
is not zero. DO NOT STOP
run r17   mode judgment   seats 4/5   holes outside#4
subjects 2 distinct | refuted 0  interpretive 0  malformed 0  unverifiable 10
cost partial: 4/5 instrumented $10.12 | input_tokens max 233k (attacker#2) cliff unknown
```

Round 16 changed 136 lines, and this round is the price of that: fourteen findings, every
one of them on surface round 16 created. `refuted 0` for the eighth round running. The
pattern is now the audit's own signature — a large fold generates a proportionate
generation, and the generation that follows a small fold is small.

**Four seats landed on one block, and the block was mine from one round ago**
(r17-coldread-2, -assumption-1, -attacker-0, -citation-0). Round 16's `MERGEPROOF` indexes
the candidate run's documents by `key`. `run.py` assigns `key` inside `cmd_wave`'s keying
loop at **1608**, which runs *after* the 1556 merge call this plan installs — so
`merge.json`'s docs carry no `key` at all, `by_key` was `{None: <last doc>}`, and
`MERGEPROOF` printed FAIL on every run including a correctly wired one. Under `set -e` that
fails Phase 8 unconditionally. Rewritten to read **`new.json`** instead: its docs carry
`key` and, through Phase 7's widened whitelist, `merged-from` / `merged-into` / `source` /
`terminal-url` / `origin-key` — every field the test needs, in one place, after keying. A
`merged-from` key with no document behind it is now skipped rather than counted, so the
test can under-report but never pass falsely.

**And the deeper version of the same block** (r17-attacker-1): whether a cluster folded an
unlinked cross-source pair is decided by *this week's retrieval*, not by the code, so a
correctly wired merge still died when the wave's clusters happened to be all linked or all
same-source. `MERGE-UNLINKED-FAIL` became `MERGE-UNLINKED-NONE`, the block writes to a temp
file rather than aborting, and a NONE exits 4 with `PHASE8-ESCALATE`. done_criteria (1) is
about what the run's log shows: a run without a qualifying pair has not met it, and
re-running the same question cannot change that. Phase 8's Escalation gained a second entry
naming it, ending "do not weaken the link or source conditions to make it fire."

**The `no-auth` fold contradicted a rule two hundred lines above it** (r17-coldread-0,
-assumption-3). `--apply` exits 3 `ESCALATE` on *any* `community-x` verdict other than
`serves` — which now includes `no-auth`, so the executor stopped on exactly the case the
fold added to keep it going. `no-auth` is exempted, prints `NO-AUTH community-x <path>` and
exits 0, with the reason stated: it is not a verdict about x.com at all but about a file
the owner has not made yet.

**And the same fold landed in Phase 2 only** (r17-coldread-1, -assumption-2). Phase 4 step 2
still appended `--storage-state` whenever the field was non-null, so on the live run
Playwright still throws on a missing file — the phase the fold was meant to protect. Phase 4
now makes the same `is_file()` test, omits the flag, writes `skip-reason:
"no-auth-<source_id>"`, returns `docs: []` and continues: the shape of step 2b's
`auth-expired` end of life, named differently so the record says which of the two happened.

Four more, each a real executor stopping point:
- **`merged-from` still had two meanings** (r17-assumption-0). Round 16 named `merge.json`'s
  two shapes but left Phase 6 stage 2 saying A's `why` is appended to B's `merged-from`
  trail, while Produce and `MERGEPROOF` treat it as canon keys. Stage 2 now says A's **canon
  key** goes on `merged-from` and A's `why` is carried on the `merge-evidence` row for that
  key, which gained a `why` field.
- **An ellipsis decided every `source` in `new.json`** (r17-assumption-4). `merge.cluster`
  takes a bare doc list while `candidates` is `(sid, doc)` pairs, and after the chase the
  tuple's `sid` is the *pointer's* row. `candidates = [(sid, d) for sid, d in ...]` left the
  executor to guess the pairing back. Written out: cluster the bare list, `_by_id = {id(d):
  sid}`, rebuild by identity — `merge.cluster` returns the same objects it was handed.
- **Nothing consumed `merged-into`** (r17-assumption-5) — the gap that would have made
  Phase 6 invisible. The whitelist lands it on `new.json`, but `write-order` ranks by grade,
  `published` and canon key, so every folded document still reached main as a survivor and
  the merge changed nothing observable. `write-order` now omits any document carrying
  `merged-into`.
- **Metric 9 would have failed the slot metric it gates** (r17-coldread-3). It counted only
  a `gh:`/`hf:` key or a non-empty `master.shipped`, so a chased arXiv paper — the primary
  source for a result exactly as a repo is for a tool — scored as a miss. Widened to
  `gh:`, `hf:`, `doi:`, `arxiv:`, class `literature`, or a non-empty `master.shipped`.
- **`REPORT-OK` tested one of three Acceptance claims** (r17-attacker-2): rows only, not the
  historical column or the `mode` row. Now all three.

`outside` failed a **fifth** time, and for a fifth reason — `exit 5: TIMEOUT after 900s` on
a brief already cut to one finding. The five failures were: two schema mismatches of this
session's own making, two newlines inside a URL string, and now a timeout. Three of the
five carried a substantive answer that was thrown away. Round 18 therefore uses seats' own
documented remedy for a runtime that cannot deliver — `--substitute-runtime chatgpt=grok` —
and **is reported as a fallback run**. What that costs is stated plainly, because it is not
nothing: `outside` exists partly to land off-vendor, and a substituted round has all five
seats on grok, so the cross-vendor check is gone for that round. What it keeps is the
property that matters most here — a seat with no repo access, asking an external question
the other four cannot check, whose `url_resolves` rows `verify.py` fetches and judges
independently of who proposed them.

Plan 2,138 → 2,221 lines. Placeholder scan clean. All 14 folded, none refuted.

## Round 18 — 7 findings, no holes, six folded and one for the owner

```
seats-rounds exsource-jev-a41e491b round 18: 7 findings (coldread=1, assumption=1,
attacker=3, citation=1, outside=1), 7 without disposition — NOT ZERO. DO NOT STOP
run r18   mode judgment   seats 5/5   holes none
subjects 3 distinct | refuted 1  interpretive 0  malformed 0  unverifiable 4
cost: $9.40 | input_tokens max 239k (assumption#1) cliff unknown
[seats] substituted outside: chatgpt -> grok
```

A **fallback run**: `outside` ran on grok, not on the owner's ChatGPT app, after five
consecutive failures there. All five seats landed, no holes, and 14 → 7. This is also the
first round in eighteen with a non-zero `refuted`, and the first with an **owner**
disposition.

**The `refuted` is on a locator, not a claim** (r18-coldread-0). `verify.py` refuted the
`text_at` because the seat gave line 594 while the sentence it quoted sits at 593. The
substance is right and was checked against the file: round 17's `no-auth` fold landed in
the `storage-state` field bullet and in Phase 4 step 2, and **not** in Phase 2's
`measure.py` body — the third and last place that passes the flag. It still appended
whenever the field was non-null, so Playwright throws on a missing file, or the row
measures `login-wall` and `--apply` escalates on the one condition whose entire remedy is a
single command the owner runs once. `measure.py` now makes the same `is_file()` test and
**assigns** verdict `no-auth` rather than deriving it from the payload. A refuted locator
is not a refuted finding, and the trail records which of the two this was.

**Three seats, one clause, mine from last round** (r18-assumption-0, -citation-0,
-attacker-0). Round 17's `merge.cluster` snippet said the call returns the documents "with
the folded ones dropped". Four other places require the opposite: Phase 6's own "No doc is
deleted", Phase 6's `MERGE-OK` validation looking folded documents up by url,
`write-order` omitting a document **because** it carries `merged-into` (which needs the
document to be in `new.json` to be omitted from the order), and `MERGEPROOF` resolving each
`merged-from` key to the document it names. A survivors-only return leaves all four reading
an empty set, and `MERGEPROOF` takes `PHASE8-ESCALATE` on a correctly wired fold. Corrected:
`cluster` returns **every** document it was handed, the same objects mutated in place;
"dropped from the ranked list" means exactly and only `write-order`'s omission, and nothing
is dropped from the record.

**The escalation fired before the table it was told to report** (r18-attacker-1). The
Escalation entry says to report the `MERGEPROOF` line *with the table*, and the exit-4
branch ran before `compare.py` had written it — the owner would get one line and no table,
on the one escalation whose whole purpose is to let them judge the run. `compare.py` now
runs first, `COMPARE PASS` is still required, and the escalation message names the report's
path.

**`|| true` turned a crash into a retrieval hole** (r18-attacker-2). Any non-zero exit from
the `MERGEPROOF` block — a bad path, a malformed `new.json`, an import failure — produced no
`MERGE-UNLINKED-OK` and was reported as `PHASE8-ESCALATE`, sending the owner to widen a
question that was never the problem. The exit code is captured as `MPRC`; a non-zero value
is `PHASE8-FAIL` with the temp file named, because the block prints OK or NONE and exits 0
by construction.

### The owner disposition: r18-outside-0

`outside` returned one `url_resolves` finding and it **held** — `verify.py` fetched the page
and found the `expect_contains` string. It is the fact G17 and G19 rest on, the plan named
it "**Unverified, and verified first**" at Phase 2, and it points **against** the design now
in the plan.

`https://github.com/microsoft/playwright-python/issues/2405`, opened 2024-04-15, closed. A
`twitter.com` `auth.json` captured with `npx playwright codegen twitter.com --save-storage`
works with `headless=False` and fails with `headless=True`; the reporter's own words are
"the cookie can only use in" a headed context. So the failure mode is **headless
detection**, not `storageState` replay as such. What this is: one user report, on a closed
issue, about twitter.com in April 2024. Strong enough to flag; not strong enough to call
settled for x.com in 2026.

A measurement made while dispositioning narrows the options: **jev-browser already launches
headed on an environment variable.** `dist/navigate.js:260` reads
`chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" })` — headed mode needs
no patch, no clone, and nothing G14 fences (`--no-typing` holds, no action becomes
state-changing).

The plan today says: measure first, and if it fails, X's value is gone and `community-x`
falls to G18's `stub`. The split is whether a **headed `community-x` worker** is added as a
middle rung between that measurement and the stub. Two survivable options, materially
different work, and the cost is on the owner's own machine — so it is escalated, not
settled, per grill-plan's stage-asymmetric rule. **Nothing was written into the plan on this
finding**, and the audit loop is paused at this round rather than spending another
generation on text the answer may rewrite (G17, G18, G19, Phase 2's `community-x` row,
Phase 4's auth check, and Phase 8's `x-session` mode row all turn on it).

Plan 2,221 → 2,244 lines. Placeholder scan clean. Six folded, one owner, none standing.

## Owner decision, 2026-09-24 — G20: `community-x` runs headed

The r18-outside-0 escalation came back. The owner's words, verbatim:

> まあxくらいは妥協か.このpc画面で支障出ても仕方ないか.

The headed rung is added, between Phase 2's measurement and G18's stub. Written as a new
Global Constraint **G20** rather than as a note on `community-x`, because it touches five
phases and an executor reading any one of them has to see it.

What went in:
- **G20** states the decision, its evidence and its limits. The evidence is
  `microsoft/playwright-python#2405` (2024-04-15, closed): a `twitter.com` `auth.json`
  captured by `npx playwright codegen --save-storage` works with `headless=False` and fails
  with `headless=True`. G20 says in its own text that this is **one user report about
  twitter.com in 2024** — enough to choose the configuration the report says works, not
  enough to skip Phase 2's measurement, which still runs. It also records that headed
  changes nothing about the fences: `--no-typing` still holds (G4), G14's action surface is
  still click / select / scroll / back / done with no `submit` in the package, and
  `out_of_scope`'s 「ログインや投稿など状態を変えるボタン操作」 is untouched — a headed
  browser is watched, not operated.
- **It costs no patch.** `dist/navigate.js:260` reads
  `chromium.launch({ headless: process.env.JEV_BROWSER_HEADED !== "1" })`, measured
  2026-09-24. One environment variable on one row's workers.
- **`JEV_BROWSER_HEADED` goes into `STRIP_KEYS`** — not to keep it off the worker but to
  keep it *off by default*. The value `"1"` left in the owner's shell would otherwise open a
  window for every worker of every row. `worker_env(headed=True)` sets it after the strip,
  which makes that call the only way it is ever set.
- **`worker_env` takes the flag**: `worker_env(headed: bool = False)`. Every call site
  passes `headed=bool(row.get("headed"))`; callers with no row take the default.
- **A row field `headed`**, `true` on `community-x` only, beside `storage-state` — a field
  rather than a hardcoded source id, so a second row that later needs a session is one
  field of work, and a legacy row's missing key reads as `false`.
- **Phase 2's `measure.py` measures headed**, because measuring the session headless would
  measure a configuration the run never uses and answer the wrong question.
- **Phase 4 passes the same value to the list call and every candidate call**: a row that
  needs a headed context for its list page needs one for its documents, and switching
  halfway would be exactly the fresh-headless replay the evidence says x.com challenges.
- **Phase 1's FENCE proves both arms**: `JEV_BROWSER_HEADED=1` is set in the validation's
  own shell and must be absent from the default `worker_env()`, and present as `"1"` in
  `worker_env(headed=True)`. A `worker_env` that ignored its argument would pass a
  default-only test.
- **Phase 2's Escalation gained three qualifiers.** It now fires on a `login-wall` measured
  **headed, with a present storage-state file**. `no-auth` is not it (the file is not there
  yet, exit 0), and a headless `login-wall` would only mean the run was configured wrong.
  A headed `login-wall` with the session present is the case where the session itself was
  refused, and there is no rung below it.
- **An alternative for no display**: an ssh session or a `$DISPLAY`-less box makes Chromium
  exit at launch. Visible condition named, the row falls to G18's stub **for that run only**
  with `skip-reason: no-display-for-headed`, and the run continues. Not an escalation — the
  owner's decision was about a window they can see, and there is none to show.
- **Phase 8's `mode` row** carries `x-headed` against `x-headless`, so the comparison says
  which context the X row actually ran in. A run whose X row served *headless* would mean
  the evidence G20 rests on no longer describes x.com, and the table is where that shows.

Plan 2,244 → 2,315 lines, 20 Global Constraints. Placeholder scan clean. The audit loop
resumes at round 19 on this diff.

## Round 19 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 19: 9 findings (coldread=3, assumption=1,
attacker=3, citation=0, outside=2), 9 without disposition — NOT ZERO. DO NOT STOP
run r19   mode judgment   seats 5/5   holes none
cost: $8.00 | input_tokens max 146k (citation#3) cliff no
```

A **fallback run**: the owner's ChatGPT desktop app was up but without its debug port, and
`ask.py up` refuses to kill a running app (`chatgpt-app/SKILL.md:14` — "a running app
cannot be given one afterwards"), so `outside` ran under
`--substitute-runtime chatgpt=grok`. Same-vendor, so `outside`'s rows this round carry the
cross-vendor loss the seat exists to avoid. `citation` returned zero for the first time.
All nine findings were on G20, the owner's headed decision — the first generation to see
it — and all nine were **folded**; none refuted.

Four distinct defects, nine findings:

1. **The headed alternative had no home in the script that would meet it**
   (`coldread-1`, `assumption-0`, `outside-0`). Phase 1 said a headed `community-x` that
   cannot open a window falls to a stub and the run continues; Phase 2's `measure.py`
   had no verdict for a launch failure, so it fell to `error`, and `--apply` turns any
   `community-x` verdict but `serves` and `no-auth` into `ESCALATE` exit 3. The plan
   promised continue and specified stop. Fixed: a sixth verdict `no-display`, defined by
   the **launch itself raising** on a `headed` row before any navigation; `--apply` gains
   a second exception beside `no-auth`, and it is the one verdict that *does* stub
   `community-x` (`skip-reason: "no-display-for-headed (measured <date>)"`, exit 0). The
   sentence "`--apply` never stubs `community-x`" is corrected to "not on a verdict about
   x.com". Phase 2's alternatives list carries the bullet as well, because an executor may
   read Phase 2 without Phase 1.
2. **The visible condition was the wrong variable** (`outside-1`). The bullet read the
   condition off `echo $DISPLAY` being empty. `DISPLAY` is unset on this Mac and headed
   Chromium opens a Cocoa window anyway, so an executor who gated on it would stub
   `community-x` on **every local run** — losing the row G20 was accepted to keep. The
   condition is now the `no-display` verdict, decided by where the exception came from,
   and the bullet says in so many words that it is not `$DISPLAY`.
3. **`ROWS-OK` never required the switch G20 turns on** (`coldread-0`, `attacker-1`).
   Every `worker_env` call site reads `bool(row.get("headed"))`, so a `community-x` row
   with the key absent passes the gate and runs headless — Phase 2 then measures a
   configuration the plan does not ship. Both arms are now asserted: the row's own clause
   gains `x.get('headed') is not True`, and a new `headedrows` list must equal
   `['community-x']`, mirroring the `stateful` check beside it.
4. **`MERGEPROOF` could not reach its own failure handler** (`coldread-2`, `attacker-0`).
   The Phase 8 fence runs under `set -e`, and `( ... ) > "$MP" 2>&1; MPRC=$?` aborts the
   shell at the subshell, before `MPRC` is assigned — so `PHASE8-FAIL`, the branch that
   names the temp file and distinguishes a crash from `MERGE-UNLINKED-NONE`, never ran on
   the one case it exists for. Measured rather than reasoned: bash exits 7 on the bare
   form and prints `reached MPRC=7` on `if ( … ); then MPRC=0; else MPRC=$?; fi`, which is
   exempt from `set -e`. Rewritten to the `if` form with the measurement in a comment.
5. **The `mode` row was checked for existence, not content** (`attacker-2`). Acceptance
   reads `x-headed`/`x-headless` off that row as G20's signal; the validation only tested
   that a first cell said `mode`. `compare.py`'s contract now fixes the row's shape
   (`| mode | n/a | <candidate tokens> | n/a |`) and the check requires exactly one token
   from each of the three pairs, matched as whole tokens so `wave0` is not found inside
   `wave0-absent`. Tested live against five synthetic reports: the two well-formed ones
   pass; both-tokens, missing-pair and missing-row all fail. The comment block is
   backtick-free — it sits inside a shell double-quoted string, where a backtick would be
   run as a command.

Plan 2,315 → 2,369 lines. Placeholder scan clean. The three embedded Python snippets
(`ROWS-OK`, `REPORT-OK`, `MERGEPROOF`) compile.

## Round 20 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 20: 3 findings but holes ['outside'] — a hole
is not zero. DO NOT STOP
run r20   mode judgment   seats 4/5   holes outside#4
cost: $5.09 | input_tokens max 40k (outside#4) cliff no
```

`citation` zero for the second round. `outside` is a **hole**, not a zero:
`single-turn reply from a tooled seat (num_turns=1): worker answered without looking`
seat ran substituted on grok for the second round running, and a resumed grok seat given a
diff answers in one turn — the same failure as rounds 11 and 15. The remedy is the seat's
own runtime, which needs the owner to quit the app (`ask.py up` refuses to kill it); the
fallback remedy of record is `--fresh`, which broke the same deadlock at round 15.

All three landed findings were on **the `mode` row round 19 added** — the seats caught a
gap in that round's own fix:

1. **The X pair had no token for a run with no X row** (`coldread-0`, `assumption-0`).
   Round 19's check demanded exactly one of `x-session` / `x-auth-expired`. But round 19
   *also* added the `no-display` stub, and `no-auth` already left the row unmeasured — in
   both cases `community-x` never ran and neither token is true, so the executor would
   have had to invent one or fail Phase 8 on a path this plan itself sends it down. Fixed:
   the pair becomes a **group of three** with `x-absent`, and the context group
   (`x-headed` / `x-headless`) is **omitted entirely** when `x-absent` is present, because
   a row that did not run ran in no context. Phase 1's and Phase 2's bullets, which both
   said the row reads `x-headless` on a no-display stub, are corrected to `x-absent` —
   `x-headless` there would have claimed a headless X run that never happened, which is
   the exact misreading G20's token exists to prevent.
2. **The contract's `n/a` cells were never checked** (`attacker-0`). The Acceptance
   required the baseline and historical cells to be the literal `n/a`; the validation
   read tokens off the whole line and never looked at those cells, so a row carrying
   numbers there printed `REPORT-OK`. The table's five columns are now fixed in
   `compare.py`'s contract (`| # | metric | baseline | jev | <historical run id> |`, and
   the `mode` row takes the same five), the check reads cells by position, requires cells
   3 and 5 to be `n/a`, and takes the tokens from the **candidate cell alone**.

Re-tested live on eight synthetic reports: `wave0 x-session x-headed`,
`wave0-absent x-absent` and `wave0 x-auth-expired x-headless` pass; a context token beside
`x-absent`, a missing context token, two tokens from one group, a number in the baseline
cell, and a missing `mode` row all fail. Plan 2,369 → 2,392 lines.

## Round 21 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 21: 4 findings (coldread=1, assumption=1,
attacker=0, citation=1, outside=1), 4 without disposition — NOT ZERO. DO NOT STOP
run r21   mode judgment   seats 5/5   holes none
cost: $6.40 | input_tokens max 141k (coldread#0) cliff no
```

`outside` landed this time (still substituted to grok; the ChatGPT app was still up
without its debug port). `attacker` zero. **Three seats found the same line**, which is
what a converging audit looks like: round 20's fold changed the `no-display` mode token to
`x-absent` in Phase 1, in Phase 2's alternatives and in the Phase 8 check — and missed the
**fourth copy inside `measure.py --apply`'s own contract**, which is the sentence an
executor writing that script actually reads. Fixed there too, and it now names `x-headless`
as the one value `REPORT-OK` rejects outright. Every remaining `x-headless` mention was
re-read: five, all correct.

`outside`'s row was a `url_resolves` on `microsoft/playwright-python#2405` carrying
`the cookie can only use in` — **corroboration, not a defect**: the same issue G20 already
cites by number with the same quoted words, confirmed to still carry them. No plan change.

**Found while fixing, not by a seat**: the `mode` row named five tokens and no phase said
where any of them came from — a value no phase defines, which is a placeholder by the
skill's own list. Closed in the same pass:
- `jevenv.log_call` gains `headed: bool = False` and writes it into each
  `api-calls.jsonl` line. That line is the **only** place a run can keep the fact: the
  environment is built per call and thrown away, and the payload's top-level keys are
  fixed. Every worker passes `headed=bool(row.get("headed"))`, the same expression it
  passes to `worker_env`, so the two cannot disagree.
- Phase 1's FENCE round-trips it through a throwaway run dir and asserts
  `[True, False]` over two logged calls — a `log_call` that accepted the argument and
  dropped it would pass every other check in that fence and cost Phase 8 its G20 signal.
- `compare.py`'s contract now derives all five tokens from the candidate run's own
  records: the wave-01 query file's length against the baseline's (`wave0`), the presence
  of `waves/*/dispatch/community-x.json` (`x-absent`), that file's `skip-reason` prefix
  (`x-auth-expired`, which covers both `auth-expired-` and `no-auth-`), its absence
  (`x-session`), and a `"headed": true` line in `api-calls.jsonl` (`x-headed`).
- `x-session` is redefined as **about the session, not the yield**: a row that ran under
  its session and returned nothing is still `x-session`. The old wording ("returned
  documents") left a run that ran cleanly and found nothing with no true token at all.

Plan 2,392 → 2,433 lines. The FENCE block compiles and carries no backtick (it is a shell
double-quoted string).

## Round 22 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 22: 6 findings (coldread=1, assumption=2,
attacker=1, citation=1, outside=1), 6 without disposition — NOT ZERO. DO NOT STOP
run r22   mode judgment   seats 5/5   holes none
cost: $12.85 | input_tokens max 158k (outside#4) cliff no
```

The last round with `outside` substituted to grok. Four of the six seats landed on **one
contradiction**, all pointing at the same clause:

1. **`no-auth` was filed under two tokens at once** (`coldread-0`, `assumption-1`,
   `citation-0`, `outside-0`). Phase 2's `no-auth` verdict does **not** stub the row:
   `--apply` leaves it `active` and exits 0, so at run time the row **is** dispatched,
   browses logged out, and writes `skip-reason: "no-auth-<source id>"` into its own
   payload. That is a row that ran without a session — `x-auth-expired` — and listing it
   under `x-absent` as well gave the executor two tokens for one state and a failing xor
   if it wrote both. The `x-absent` clause now names only the stub cases, and the
   paragraph says why `no-auth` is not one of them — which is the same reason these tokens
   are derived from the run and not from `sources.json`.
2. **The skip-reason was read at the wrong level** (`assumption-0`). `dispatch.py` stores
   a worker's whole return value under `payload` — the plan's own Phase 7 already reads
   wave 00's documents as `payload.docs[*]` from the same kind of file. The derivation now
   reads `payload["skip-reason"]`, and states what a top-level read would cost: it finds
   nothing and silently labels every skipped run `x-session`, hiding G17 and G20 instead
   of reporting them.
3. **`REPORT-OK` proved the row was well formed, not that anything derived it**
   (`attacker-0`) — the sharper form of round 20's finding. A `compare.py` printing a
   fixed `wave0 x-session x-headed` would have passed. Phase 8 now **re-derives the X
   tokens from the run's own artefacts** (the dispatch file's presence, its
   `payload["skip-reason"]` prefix, a `"headed": true` line in `api-calls.jsonl`) and
   requires the row to match, printing `want` and `got` on a mismatch. The `wave0` token
   is left out on purpose: its inputs are the two query files the same table already puts
   side by side.

`MODEPROOF` tested live on six synthetic runs: `x-absent` with no dispatch file,
`x-auth-expired x-headed` over a `no-auth-` payload, `x-auth-expired x-headless` over an
`auth-expired-` payload and `x-session x-headed` over a real payload all pass; a row
claiming `x-session` over a `no-auth-` payload and a row claiming `x-absent` over a real
dispatch file both fail with their `want`/`got`. Plan 2,433 → 2,470 lines.

### The `outside` seat's runtime, resolved

`outside` ran substituted for rounds 19-22 on a false premise of mine: I polled
`ask.py status --port 9335`, got `alive: false`, and reported the app unreachable. 9335 is
the **usage example for a second instance**; the owner's live instance was on 9336, and
`ask.py`'s send path claims a window on any live instance regardless of the default port.
The seat was reachable the whole time. `chatgpt-app` was corrected so the same misread
cannot recur (`status` now reports `alive_elsewhere`, `up` no longer sends the owner to
Cmd+Q an app that is reachable, and two regression tests pin both). Round 23 runs
`outside` on its own runtime, unsubstituted.

## Round 23 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 23: 1 findings (coldread=0, assumption=0,
attacker=1, citation=0, outside=0), 1 without disposition — NOT ZERO. DO NOT STOP
run r23   mode judgment   seats 5/5   holes none
cost partial: 4/5 instrumented $5.49 | input_tokens max 115k (citation#3) cliff no
  outside#4   0 findings   runtime chatgpt   model chatgpt:5.6 高
```

The first round with `outside` on its own runtime. It was substituted to grok from round
19 through 22 — not because chatgpt was down, but because this session misread a single
dead debug port as an outage (see "The `outside` seat's runtime, resolved" under round
22). Unsubstituted here, it landed through the digest brief chatgpt gets in place of a
resume, and returned zero. Three of the four grok seats also returned zero on their
resumed sessions.

**The one finding: `wave0` was asserted, never derived.** Round 22 added MODEPROOF so the
`mode` row could not be typed by hand, and it deliberately left the `wave0` / `wave0-absent`
pair out, on this reasoning, written into the block: "its inputs are the two query files
this same table already puts side by side." `attacker` checked the table. It does not:
the nine metrics are claims, duplicates, body, date, substance, read load, cost, adopted
rows and primary reach — not one of them is a query-file count, and nothing in the report
puts the two runs' wave-01 query files together. The only other check on that token is
REPORT-OK's `one('wave0', 'wave0-absent')`, which asks that exactly one of the pair is
present and never which. A `compare.py` that printed a fixed `wave0` therefore passed
both gates, and G16's alternative — the lift produced no terms — would be reported as the
lift having landed.

Folded: MODEPROOF now takes `$SHELF/runs/$BASE` as a second argument and derives the token
from `len(shared)` in each side's `waves/01/queries.json` — greater is `wave0`, equal is
`wave0-absent`. A candidate shorter than the baseline is neither: G16's lift is additive,
so a shrunk list is a lift that replaced instead of appending, and it prints
`MODE-DERIVED-FAIL lift not additive: base shared=N cand shared=M` rather than being filed
away as a quiet no-op. Measured on seven synthetic runs: the three honest rows print
`MODE-DERIVED-OK`; a row claiming `wave0` over an equal-length file, a row claiming
`wave0-absent` over a grown one, a shrunk file, and round 22's `x-session`-over-`no-auth`
case all fail with `want`/`got`. Plan 2,470 → 2,488 lines.

## Round 24 — 2026-09-24

```
seats-rounds exsource-jev-a41e491b round 24: 0 findings but holes ['outside']
 — a hole is not zero. DO NOT STOP
run r24   mode judgment   seats 4/5   holes outside#4
[seats] FAIL outside :: missing required keys: findings
cost partial: 4/5 instrumented $5.08 | input_tokens max 16k (citation#3) cliff no
```

All four grok seats returned zero on the round-23 fix. `outside` holed. It is not the
round-20 failure again: that one was grok answering in one turn without looking, and this
seat ran on chatgpt, replied, and the reply parsed — `chatgpt.py` returns a different
error ("no JSON object in reply") when it does not. What came back was a JSON object
without a `findings` key. Not a weight problem either: its brief was 6,361 characters
against round 23's 6,750, and the round it landed clean on was the larger one.

**Nothing recorded what it actually said.** `run_chatgpt_worker` keeps stdout only long
enough to parse it; the "no JSON object" path carries 400 characters of the reply into the
error, but the missing-key path carried only the key's name. So the round landed with a
hole and no evidence — an empty object, an answer filed under another name and an answer
nested one level deep are all the same line. Fixed in the instrument, not in the plan:
`scripts/chatgpt.py` now puts the reply's top-level keys and 300 characters of the object
into the error, and `test_a_missing_key_carries_the_reply_it_was_missing_from` holds it
(17 passed). The plan is untouched by this round.

Round 25 re-dispatches whole — `rounds.py` has no per-seat re-run, and a hole is not zero.

## Rounds 25-26 — 2026-09-24

```
round 25: 0 findings but holes ['coldread', 'assumption', 'attacker'] — a hole is not zero
[seats] FAIL coldread/assumption/attacker :: single-turn reply from a tooled seat
round 26: dispatching 4 seats; carrying citation (plan unchanged since their last read)
round 26: 9 findings (coldread=2, assumption=6, attacker=1, outside=0, citation=carried)
run r26   mode judgment   seats 4/4   holes none
```

**Round 25 was an instrument defect, not a review.** Round 24's only failure was
`outside`'s unparseable reply, so the plan did not change — and `rounds.py` has no per-seat
re-run, so the whole round went out again. A resumed seat is sent the diff since its own
last read; with an empty diff the brief says so and tells it **not to re-read**. A tooled
seat that obeys answers in one turn, and `grok.py` fails a single-turn tooled reply as a
worker that never looked. Three of four clean seats became holes, a hole is not a zero, so
the next round would go out over the same unchanged plan: the loop could not close.

Fixed in seats, not here. `rounds.py` now **carries** a seat whose `ok`/zero already
stands on a byte-identical draft (`<seat>=carried`), re-dispatching only the seats that
holed or that found something — a disposition is new information even when the text did
not move. The second path is closed too: a seat dispatched over an empty diff because its
own finding was refuted now gets a brief that overrides the "do not re-read" line and says
why. `chatgpt.py` keeps the reply's keys and 300 characters in the missing-key error, so
round 24's hole would have been diagnosable. Three regression tests; seats: 808 passed.
grill-plan's audit section gained the rule for the session: a round whose only defect is a
hole leaves the draft untouched, do not edit the plan to manufacture a diff, and do not
read carried zeros as a fresh pass.

**Round 26 cost more than it saved.** The three seats that holed had lost their sessions,
so they came back as fresh readers over the whole 2,488-line draft and returned **nine
findings, every one of which verified against primary sources**. None was a ripple of an
earlier fold; all nine were wiring the resumed passes had never re-opened.

Four broke the wired run outright:
- `cmd_rank` (`run.py:1734-1740`) builds its key set from **every** doc in `new.json` and
  dies `ORDER-KEYS` unless the order file matches it exactly — while `write-order` omits
  `merged-into` docs by design and `merge.cluster` keeps them in `new.json` by design. Any
  wave that folded anything exits 2 before Phase 7's Acceptance, and Phase 8 runs the same
  `rank` on both sides. Past the exit: the entry loop raises `KeyError: 'rank'` at
  `run.py:1761` on the first folded doc, and `ranked_docs` would sort folded docs to the
  front at rank 0 and write them into `explain.md` and the study guide — the ranked list
  Phase 6 exists to keep them out of. Sixth `run.py` site: split `live` off `docs`; the
  equality test is kept, not loosened to a subset.
- `format_doc_section` (`run.py:743`) fills `explain.md`'s `claim:` line from **`why`**,
  and `cmd_adopt` (`run.py:2243`) takes the shelf row's `claim` from that very line. The
  claim span would never reach the row, and `main_unread` clause 2 — BLOCK when a row's
  `claim` is not byte-identical to its doc's — would BLOCK this phase's own Acceptance.
  Phase 7 had listed the `SKILL.md` sentence that describes the behaviour and not the code
  that produces it.
- The `EACCES` alternative installed `@jkudish/jev-browser@0.4.1` **from the registry** —
  the stock build G18 exists because of. `jev_browser_accepts_storage_state()` stays false
  on it, so Phase 1 could never print `FENCE-OK`. Now two commands, the second being
  `npm i --prefix … .` from the patched clone.
- Metric 3 reads `material.body` off "adopted docs", but `cmd_adopt`
  (`run.py:2298-2318`) writes a fixed row dict with **no `material` key**: a `compare.py`
  that read shelf rows would score every jev document 0 and fail its own 0.9 gate on a
  correct run. The metric now names the join back to the wave doc.

Three were jev calls outside their own fence:
- `jevjudge.judge` and `jevjudge.dates` took no run dir and no env — and they are the
  **most numerous** jev calls in the plan, one of each per candidate page. Unfenced they
  carry the ambient API keys past G3; unlogged they are missing from done_criteria (3)'s
  evidence and from metric 7's cost, by that same bulk. Both now take `run_dir` and
  `headed`.
- `merge.cluster` took `docs` and `run_id` only, so stage 3's `jev match` calls had
  neither. It now takes `run_dir` as a third argument — the material root and the shelf
  run tree are different trees and neither is derivable from the other.
- Phase 4's step-2 call site said only "logged via `jevenv.log_call`". MODEPROOF derives
  `x-headed` from that one line, so the default would report a headed `community-x` run as
  `x-headless`.

Two were fields promised and never produced:
- `title` appears **nowhere** in Phase 4's produced keys. Without it `merge`'s stage-3
  blocking arm over title tokens never fires, leaving the same-row arm — which cannot
  produce a cross-source fold — and the ±14-day arm, so done_criteria (1) would rest on
  two documents happening to be dated a fortnight apart. It also left every `explain.md`
  heading a canon key, and handed the jev side a **gated** metric (6, main's read load)
  won on a field it had simply left empty. Step 3 already scores the anchor text; step 5
  now writes it.
- Phase 6's Produces still named done-criteria (1) as a `merge.json` `docs` reader, which
  round 17 moved to `new.json` because `merge.json`'s docs carry no `key`.

All nine folded. Plan 2,488 → 2,583 lines.

## Round 27 — 2026-09-24

```
round 27: 7 findings (coldread=1, assumption=1, attacker=2, citation=2, outside=1)
run r27   mode judgment   seats 5/5   holes none
cost partial: 4/5 instrumented $13.45 | input_tokens max 290k (coldread#0) cliff unknown
```

Six folded, one to the owner. Two of the six were about round 26's own folds, which is
what the same seats in dialogue are for.

- **The round-26 `cmd_rank` fix would have failed a gate it never opened.**
  `gate.py:552-578 check_ranking_consistent` BLOCKs unless `ranking.entries`' key set
  equals every doc key in every wave's `new.json` — the folded ones included — and
  `gate.py all` is required by both Phase 7's Acceptance and Phase 8's `run_side`. Ranking
  only the live documents exits 0 and then fails the gate. The entry loop now walks every
  doc: a folded one gets `"rank": doc.get("rank")` and **`"status": "merged"`**,
  `rebuild_ranking`'s partition widens to `{"rejected", "merged"}` so it sorts to the tail
  instead of among the survivors, and `cmd_adopt`'s skip tuple takes `merged` — without
  that last one a folded grade-A document is **adopted to the shelf as a second row**, the
  merge undone at the last step. `merged` is a new word rather than a reuse of `rejected`,
  which `run.py:1875` and `1916` write for a document that was judged and turned down.
- **The line number in round 26's own citation was wrong.** `run.py:1731` is `cmd_rank`'s
  `rd`; `cmd_wave` binds the same helper at **1252**, which is the `rd` in scope at the
  1556 merge insertion. `assumption` and `citation` found it independently.
- **`title` had one producer and two paths.** Step 7 skips steps 1-3 for a partner row and
  for every chase document, and step 3's anchor was the only source — so every *terminal*
  document, exactly the ones stage 2 keeps and `adopt` writes to the shelf, would arrive
  blank. A second arm reads the body's own first ATX heading, the canon key is last, and
  it is one function (`jevjudge.title_of`) so the two paths cannot compose titles
  differently and make `merge`'s stage-3 blocking arm depend on which path a document took.
- **Both validations passed on the thing they had just stopped testing.** `SMOKE-OK` never
  looked at `title`, so `PHASE4-PASS` would print on empty ones. `MERGE-OK` never opened
  the throwaway run dir, so a `cluster` that ignored the new `run_dir` and called jev
  outside `worker_env` still printed `PHASE6-PASS` — the G3 hole that argument was added
  to close. Both now assert it.

**To the owner (`outside`, one finding, disposition `owner`).** The seat cited
`github.com/diagrid-labs/dapr-content-search/blob/main/community-automation.md`. Fetched
and verified: the page exists and says what was quoted — a **visible** Chromium captures
the X login, the state is serialised to `auth/x_state.json`, and "subsequent `--platform`
runs load that JSON file into a new headless browser context — no login prompt appears."
It is one project's design document, not a measurement of what x.com challenges, and the
seat said as much itself. It bears on **G20**, which is the owner's own accepted decision
in their own words, so nothing was folded into the plan and no rebuttal prose was written
there either. The plan already carries the visible condition: Phase 8's `mode` row prints
`x-headed` or `x-headless`, and a run that served headless is where this would first show.

Plan 2,583 → 2,629 lines.

## Round 28 — 2026-09-24

```
round 28: 5 findings (coldread=1, assumption=1, attacker=1, citation=1, outside=1)
run r28   mode judgment   seats 5/5   holes none
cost partial: 4/5 instrumented $9.57 | input_tokens max 134k (citation#3) cliff no
```

Four folded, one to the owner. Three of the four are the same defect found from three
angles, and it is a defect round 27's own fold introduced — the second round running in
which the seats caught the fix rather than the draft.

- **`title_of`'s only call site could not run on either path.** Round 27 added
  `jevjudge.title_of(anchor, body, key)` with a no-anchor arm for terminal and chased
  documents, and wrote the call into Phase 4 step 5 as
  `title_of(cand.get("anchor"), body, canon.key(doc["url"]))`. Two faults, both real:
  step 6 is `url`'s only producer and runs *after* step 5, so `doc["url"]` is a
  `KeyError` on the first document; and step 7 says the partner path skips steps 1-3,
  which is the only place `cand` is bound, so the call is a `NameError` on exactly the
  path the no-anchor arm exists for. Folded: step 5 now reads `canon.key(cand["url"])`
  with a sentence saying why it is not `doc["url"]`; step 7 now binds
  `cand = {"url": p["url"], "anchor": None}` per pointer, the same shape step 3
  produces, so steps 4-6 run over a partner document unchanged; step 4's head names the
  candidate on both paths. `p["why"]` is named as what a partner title must *not* come
  from — it is `run.py`'s prose about the chase, not the document's name.
  (coldread#0, assumption#1, citation#3.)
- **The merged-status contract had no check.** `gate.py`'s `check_ranking_consistent`
  compares key sets and never reads `status`, and Phase 7's Validation only greps the
  four new gate names out of `gate.py all`, so an entry left `"status": "live"` — or a
  `cmd_adopt` skip tuple that never gained `merged` — prints `PHASE7-PASS` while a
  folded grade A/B document is adopted to the shelf: Phase 6's merge undone at the last
  step. A wired smoke cannot be relied on to fold anything either. Folded: Phase 7 now
  states the contract as three `test_wiring.py` assertions over a synthetic three-doc
  wave — `rank` keeps all three keys and gives the folded one `status: merged` with
  `rank: None`, `rebuild_ranking` sorts it behind every live entry, and `cmd_adopt`
  writes no row whose `source-urls` carry its url. `pytest test_wiring.py` already runs
  first in the Validation block. (attacker#2.)
- **G20, third time.** `microsoft/playwright-python#2405` again. Disposed `owner`: the
  report was put to the owner verbatim twice and the headed row kept both times
  (2026-09-24 「まあxくらいは妥協か」 and said #13 「困らないよ.走らせてOK」). G20 quotes
  both; Phase 8's `mode` row still prints which context the row actually ran in.
  (outside#4.)

Also fixed while in the file: Phase 4's Consumes line said "all six of Phase 3's
Produces, because step 5 below calls all five".

Plan 2,634 → 2,664 lines.

## Round 29 — 2026-09-24

```
round 29: 5 findings (coldread=1, assumption=1, attacker=1, citation=1, outside=1), 5 without disposition — NOT ZERO. DO NOT STOP
```

```
run r29   mode judgment   seats 5/5   holes none
subjects 1 distinct | refuted 0  interpretive 0  malformed 4  unverifiable 0
cost: no seat was instrumented | input_tokens max 202k (coldread#0) cliff unknown
runtime codex (openai) for the four tooled seats; outside on chatgpt:5.6 高
```

- **All four tooled seats returned one finding each and all four were the same finding** —
  the second consecutive round in which the panel converged on my own previous round's
  fix rather than on the original draft, and the first in which every tooled seat found
  it independently. Round 28's merged-status test contract (Phase 7, assertion 1) demanded
  that the folded `ranking.json` entry carry `"rank": None` on disk. Verified against
  primary source and the seats are right: `cmd_rank` calls
  `entries = rebuild_ranking(entries, order_index)` at `run.py:1774`, *before*
  `write_json(rd / "ranking.json", ranking)`, and `rebuild_ranking` closes with
  `for i, e in enumerate(combined, 1): e["rank"] = i` (`run.py:1025-1026`) over
  `live + rejected` — the tail is renumbered with the head. The `None` the entry is born
  with (`"rank": doc.get("rank")`, the folded doc having been skipped by the `live` split)
  survives only until that call. Assertion 1 as written would have failed a *correct*
  implementation. Folded: assertion 1 now asserts what `rebuild_ranking` produces — all
  three entries carry integer ranks, the folded one strictly greater than either live one
  — which is the same tail-position fact assertion 2 states, and assertion 2 now says so.
  `rebuild_ranking`'s rank loop is left untouched; only its partition widens to
  `{"rejected", "merged"}` as already specified. The `doc.get("rank")` birth value is
  kept, because it is what stops `KeyError: 'rank'` on a doc the `live` split skipped, and
  the plan now states explicitly that it is a birth value and not the on-disk contract.
  Nothing else constrains the choice: `gate.py:552-578 check_ranking_consistent` compares
  key sets and never reads `rank`, and `moved_lines` (`run.py:721-733`) tolerates either
  shape.
- **outside#4 → owner**, fourth pass over the same external fact. The seat resolves
  `microsoft/playwright-python#2405` and quotes the 2024 user report that Twitter storage
  state captured headed failed on headless replay. G20 already cites that issue by number
  and year and already carries the limit the seat itself states. Nothing in the plan
  changes; the decision is the owner's and was made twice (「まあxくらいは妥協か.この
  pc画面で支障出ても仕方ないか.」 and said #13 「困らないよ.走らせてOK」).
  `community-x` stays headed.

Plan 2,664 → 2,677 lines.

## Round 30 — 2026-09-24

```
round 30: 18 findings (coldread=6, assumption=6, attacker=2, citation=4, outside=0), 18 without disposition — NOT ZERO. DO NOT STOP
```

```
run r30   mode judgment   seats 5/5   holes none
subjects 1 distinct | refuted 0  interpretive 0  malformed 0  unverifiable 18
cost: no seat was instrumented | input_tokens max 1220k (coldread#0) cliff unknown
runtime codex (openai) for the four tooled seats; outside on chatgpt:5.6 高
```

**The panel stopped being a dialogue at round 29 and nobody said so.** `SEATS_DEFAULT_RUNTIME`
is `codex` in `~/.claude/settings.json`, and seats' runtime table marks `codex`
`resumable = False` (`runtimes.py`, `resumable_names()`), so from r29 on every seat gets the
digest brief and re-reads the whole 2,700-line plan instead of the diff — `resumed_from:
null` on all five, coldread at 1,220k input tokens against 202k the round before. Two
consequences, recorded here because they change how the remaining rounds should be read:
a seat can re-raise something an earlier round already disposed (coldread#0-0 below is
round 16's escalation coming back), and a zero from this panel is the **fresh-reviewer
first-pass zero** the skill calls the stronger signal, not the cheaper same-seat one. The
setting is the owner's and is left alone. The round's yield argues it is worth its price:
four of the six coldread findings and both attacker findings are defects thirty rounds of
resumed dialogue never surfaced.

- **`material["video-url"]` had no producer anywhere in the plan** (coldread#0-1). The key
  is in the `material` shape (Phase 4 Produces), an alternative says it "keeps the url jev
  found", and a Rejected-alternatives entry promises 「url plus the final-page
  screenshot」 — but step 4 wrote `.jpg`, `.webm`, `.md`, `.visit.json` and `.meta.json`
  and nothing ever assigned it, so the constraint's 動画はurlとサムネ would have shipped as
  a permanent `null`. Step 4 now produces it by pure code over the markdown payload, one
  regex, measured 2026-09-24 against `youtu.be`, a `video.twimg.com` mp4,
  `player.vimeo.com` and a body with no video (returns `None`). A regex and not a jev call
  for the same reason `jevterms.py`'s four extractors are. The finding's second half does
  not stand and is answered in place: the サムネ **is** the final-page screenshot by
  decision, and no check can confirm a screenshot depicts a thumbnail without main reading
  an image — which is exactly what G6 forbids. Existence is what is checkable and the
  phase's Validation already tests it.
- **Phase 2 could not pass its own no-display alternative** (coldread#0-3). `--apply` stubs
  `community-x` on `no-display` and exits 0 so the run continues; the Validation demanded
  `x['status'] == 'active'`, so `PHASE2-PASS` could never print again. Split in two: the
  row's *shape* is asserted whatever its status, so a stub cannot hide a half-written row;
  its *status* passes on `active`, or on `stub` whose `skip-reason` starts
  `no-display-for-headed`, and on nothing else.
- **Phase 2 measured and never applied, and decided nothing by exit status**
  (coldread#0-2, attacker#2-0). `measure.py --apply` was reachable only from the
  alternatives, so `window-ignored` — whose whole disposal is `--apply` rewriting the
  `query-url` and extending `date.note` — was printed and never acted on, and it had no
  alternative bullet either. `--apply` is now in the `&&` chain, and `window-ignored` has
  its bullet. The `verdicts:` printer sat *after* the chain as the block's last command, so
  the block exited 0 on a `ROWS-FAIL`; it now runs inside the chain, before the gate, so
  `PHASE2-PASS` is genuinely last and the block's exit status is the row check's. This
  block carries no `set -e` by design (a `login-wall` is a planned outcome), which is why
  the last link of the chain has to be the gate.
- **`run_side` handed a failed `gate.py all` on as a good run id** (attacker#2-1). The
  defect is real and the seat's shell attribution is backwards, measured before folding:
  under `set -e`, **bash 5.3** runs a function called inside `$(...)` straight past a
  failing command and the assignment takes the status of the trailing `echo`, which is 0;
  zsh 5.9 aborts. The plan's fence says bash. Fixed with an explicit `|| return 1`, with
  the measured fact recorded beside it so it is not removed as redundant later.
- **The plan repeated, twice, the error Phase 7 edits SKILL.md to fix** (coldread#0-5):
  「wave 00, the shelf-only wave」. Wave 00 is genuinely *different on the two sides* —
  `wanted = {r["id"] for r in sources if r.get("wave") == 0} or {"shelf"}` gives
  `shelf` + `web-chatgpt` on the jev table and, on `sources.legacy.json` which carries no
  `wave` field, the empty set and so the `or {"shelf"}` arm. Both sites now say that and
  name the `mode` row's `wave0` token as where the asymmetry is recorded.
- **Six Interfaces blocks named some of what their phase takes and not the rest**
  (assumption#1, all six findings, one defect). Phase 3 said "a row dict" → now names
  `ceiling`, `raise` and the `id` prefix G12 tests, all pre-plan fields. Phase 4 read
  `bool(row.get("headed"))` at every browser and jev call site while omitting `headed` →
  added. Phase 7 declared `merge.cluster` but not `merge.report` (whose list is
  `merge.json`'s `clusters` key, which Phase 8's metric 2 reads), declared `bind` but not
  `wave` (its own `cmd_wave` filter's field), and declared none of the six Phase 4 document
  keys its widened whitelist carries → all three added. Phase 8 declared "two completed
  runs" as a prerequisite, exactly backwards: `run_side` makes both inside this phase's own
  Validation, which is what keeps them same-week and same-question → rewritten to name the
  machinery those runs need and the one real pre-existing input.
- **Four stale line citations** (citation#3, all four). `key` is assigned at `run.py:1607`,
  not 1608 (1608 is the `if not key` guard) — two plan sites. `rebuild_ranking` is called
  at `run.py:1777`, not 1774, and the rank assignment is `run.py:1027`, not 1025-1026 —
  both of those are my own round-29 prose, written from a `sed` window I miscounted.
- **coldread#0-0 → owner**, and it is round 16's escalation arriving again from a seat that
  could not see round 16. Whether the **gated** baseline should be the fresh same-week grok
  run or the historical run done_criteria names by id is the owner's; the plan serves both
  readings (`--historical` as an ungated third column) and the question is already on the
  final-review list.

Plan 2,677 → 2,784 lines.

## Round 31 — 2026-09-24

```
round 31: 30 findings (coldread=12, assumption=5, attacker=8, citation=5, outside=0), 30 without disposition — NOT ZERO. DO NOT STOP
```

```
run r31   mode judgment   seats 5/5   holes none
subjects 1 distinct | refuted 0  interpretive 0  malformed 0  unverifiable 30
cost: no seat was instrumented | input_tokens max 3841k (citation#3) cliff unknown
runtime codex (openai) for the four tooled seats; outside on chatgpt:5.6 高
```

All 30 folded, none refuted, none to the owner. The count is rising — 5, 18, 30 — because
the panel has been a fresh cold read since r29 (see round 30's note) and the plan grew
2,634 → 2,974 lines under it. That is not drift: every one of the 30 was verified against
a primary source before folding, and three of them were defects that would have broken the
run or the frame.

- **`gh auth token` ran before every worker launch, and nothing in the plan stopped it**
  (coldread#0-6, #0-7 — the most serious finding of this audit). `dispatch.py:766` is an
  unconditional `env = worker_env()` **after** the bind chain the plan edits;
  `dispatch.worker_env` (`dispatch.py:193-204`) ends by calling `gh_token`
  (`dispatch.py:174-190`), which runs `subprocess.run([gh, "auth", "token"])` and puts the
  result in the worker's `GH_TOKEN`. That is the **gh CLI, named in the constraint among
  the things this run may not use**, executed before every worker, invisible to
  `no_foreign_api` because nothing logs it, and handing the worker the credential G3's
  fence exists to strip. done_criteria (3) would have read zero on a run that made a
  forbidden call before every worker. The plan's `dispatch.py` edit is now **three** edits:
  the argv branch; `env = jevenv.worker_env(headed=…) if bind == "jev" else worker_env()`,
  so the call does not happen rather than being logged better; and skipping
  `env["HOME"] = isolated_home(...)` (`dispatch.py:165-171`) for a jev row, because that
  temp home holds one `.grok` symlink and nothing else, while Playwright's browser cache,
  `jevctl`'s config and the `~/…`-spelled `storage-state` all live in the real home.
  `test_wiring.py` monkeypatches `gh_token` to **raise** — an env-only assertion would pass
  against an implementation that still ran it and discarded the output. `no_foreign_api`'s
  paragraph now states its own limit instead of implying a log proves everything.
- **「no `submit` anywhere in the package」 was false, and an `out_of_scope` guarantee
  rested on it** (citation#3-0). Measured 2026-09-24 in the installed 0.4.1:
  `dist/navigate.js:159` marks an element clickable when its `type` is one of
  `["submit","button","checkbox","radio"]`, and a clickable element goes through the generic
  `page.click` at `dist/navigate.js:382`. An `<input type="submit">` is offered and is
  clickable; `<button>` is clickable by tag at 157 whatever its type. G14 now says the
  package fences nothing here and names the three fences that are real: the G14 tail on
  every task string, which Phase 2 asserts mechanically; `--no-typing`, so no field can be
  filled and a submittable form carries only what the page already held; and one more line
  in G18's **existing** clone patch dropping `"submit"` from the `typeAttr` list. The
  residual is stated rather than hidden — that edit does not fence a `<button>` inside a
  form, and a form-membership test was rejected because it would take away the 「次へ」and
  「もっと見る」buttons the browsing design needs.
- **Round 30's `run_side` fix was the incomplete half** (attacker#2-3). I had measured that
  bash 5.3 ignores the outer `set -e` for a function called inside `$(…)`, then guarded
  only the gate line — leaving the sixteen commands before it unguarded, so a `run.py wave`
  that died would have reached `gate.py` with an empty run. Measured both remedies: a
  nested `( set -e … )` around the whole body propagates, and so does a per-line guard.
  Took the subshell; `export` and the temp files die with it, so the `unset` went too.
- **Every Targets list named only the files its phase authors** (coldread#0-0, #0-2, #0-5,
  #0-9). Phase 1 now lists the `~/.local/src/jev-browser` clone and the global npm prefix
  the install lands in (verified `npm root -g` = `~/.local/lib/node_modules`); Phase 4 the
  material tree and its smoke run; Phase 7 the smoke's runs/rows/`index.md`, with the real
  shelf named as *not* a target; Phase 8 the two comparison runs in the owner's real shelf,
  with G7's staging rule beside them.
- **Phase 5's Targets contradicted its own Interfaces** (coldread#0-4): "modify …
  `cap_unchased_grade` at 451" against "`cap_unchased_grade` is left untouched". The
  Interfaces block is right — a self-primary doc stops reaching it once `needs-chase` is
  false.
- **`measure.py` promised logging it had nowhere to put** (coldread#0-1): `log_call`'s first
  parameter is a *run* directory and Phase 2 runs before any run exists. It gains
  `--log-dir`, defaulting to `~/.local/state/exsource/measure/<YYYYMMDD>/`. G2 asks that
  every invocation be recorded, not that every record live in a run.
- **The 60,000-character fallback removed G11's only stated protection** (coldread#0-3).
  G11 says the 16,000-character body cap *is* the mechanism holding the 32k state cap.
  Raising the fetch is safe; raising what reaches a jev call is not. `judge` and `dates`
  now take an over-cap body as consecutive ≤16,000-character windows cut on sentence
  boundaries — G12's three-sentence CJK window at a different size, so a CJK body is
  covered by the tighter rule and not windowed twice.
- **Two gated metrics had no computable definition** (coldread#0-10, #0-11 / assumption#1-4).
  Metric 1's 「per unit of main's reading」 named no denominator; it is now survivors per
  1,000 characters read, sharing metric 6's numerator so the two cannot disagree. Metric 7
  read dollars from `api-calls.jsonl`, whose line carries `ts`, `binary`, `argv`, `seconds`,
  `exit`, `headed` and no price; it now sums the `jev.est_cost_usd` Phase 4 already puts on
  each doc, and the baseline cell is the literal `n/a` — tolerable here and only here,
  because metric 7 is the one metric with no threshold.
- **Four more Interfaces gaps** (assumption#1-0…3), the same family as round 30's six:
  Phase 6's `title` (its blocking key) and `why`; Phase 7's `claim_substantive`, which it
  runs under `gate.py all` but does not write; Phase 8's `question.json` keys and the
  per-metric document keys, `published` and `master.shipped` among them.
- **Every phase with a fixed `--target` was runnable once per day** (attacker#2-0, #2-2,
  #2-4). `cmd_new` builds `r-<today>-<target>` (`run.py:1076`) and dies `RUN-EXISTS`
  (`run.py:1079`), so the second attempt after any failure died before starting — the
  opposite of what an alternatives-driven plan needs. All three targets take a `-$$` suffix.
- **Three checks that counted shapes instead of checking them** (attacker#2-1, #2-5, #2-6,
  #2-7). Phase 6's fixture tested that the worded pair folded and never that the survivor
  recorded **why** (a `merge-evidence` row scored `same`) — done_criteria (1)'s evidence,
  not its bookkeeping. Phase 8 piped `compare.py` into `grep -q`, so a `COMPARE PASS`
  printed before a non-zero exit passed; the status is now captured, and `set -o pipefail`
  is explicitly *not* the fix because `grep -q` can SIGPIPE its writer. The historical
  column was tested by the run id appearing anywhere in the file — it appears in the prose
  above the table — and the metric rows by `len(rows) == 9`, which accepts two rows numbered
  3 and no row 7. Both now check the table itself.
- **Four stale citations** (citation#3-1…4): the pointer dict is built at `run.py:1439-1444`
  and written at `1449`, not `1447-1448` (three sites); `StepRecord` has twelve fields, not
  the two the plan claimed "and nothing else".

Plan 2,784 → 2,974 lines.

## Round 32 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 32: 28 findings (coldread=10, assumption=7,
attacker=7, citation=4, outside=0), 28 without disposition — NOT ZERO. DO NOT STOP`
(codex, 5/5 seats, holes none). Dispositions: 23 folded, 1 refuted, 4 owner.

The round the draft stopped being the thing under attack. Four of the 28 are bugs I
introduced in round 31's own fixes; one is the first seat error since round 18.

- **Four self-inflicted fixes that did not work** (coldread#0-5 / assumption#1-4;
  coldread#0-6; attacker#2-4; attacker#2-5). Round 31's `test_wiring.py` spec demanded an
  environment with **none of** `jevenv.KEY_NAMES` set — but Phase 1's contract exports the
  jev key under *every* KEY_NAMES name, so the test asked for the one environment a jev
  worker cannot run in; it now names STRIP_KEYS plus `GH_TOKEN`/`GITHUB_TOKEN` and asserts
  the jev key **is** present. Round 31's Targets said Phase 7's smoke runs in a `mktemp`
  shelf; the Validation has always used `SHELF=~/Projects/exsource-shelf` and adopts into
  it — the Targets were wrong, not the Validation. The `-$$` run-id suffix round 31 added
  to defeat `RUN-EXISTS` is constant within a shell, so a retry in the same shell collided
  exactly as before (`$(date +%H%M%S)` at all three sites). And `cmd; RC=$?` under `set -e`
  never reaches the assignment — measured on this machine, bash 5.3 — so round 31's status
  capture was dead code; rewritten as `if cmd; then RC=0; else RC=$?; fi`.
- **A source attribution that overstated its row** (citation#3-2). The plan had the
  cookbook row `r-20260922-exsource-jev-literature-002` saying blocking is done in code
  before the model is called. Read 2026-09-24, the row's claim says no such thing. The
  stage-1/stage-2 design leans on that sentence, so the row is now quoted verbatim and
  blocking-in-code is labelled as this plan's own choice rather than borrowed authority.
- **Three validations that could not fail** (attacker#2-3, #2-6, #2-1). Phase 7's
  `gate.py all … || true` discarded the gate's status, so a BLOCK passed. Phase 8's
  `shaped` tested only cells[4], so a row with empty cells 2, 3 and 4 passed. Phase 2's
  no-display branch returned before checking the stub's required fields.
- **A check that only checked existence** (attacker#2-2). Phase 4 asserted the screenshot
  is on disk; a body written outside the run dir, or a video saved as `.mp4`, passed. Every
  material path is now asserted under the run root by `commonpath` and against its declared
  suffix.
- **Two Phase 2 count defects** (assumption#1-0, attacker#2-0). The Produces line said five
  fields plus one optional where the block declares nine. And `test_sources.py` carries
  `assertEqual(len(rows), 24)` at lines 26 and 56 — a literal registry size, the exact
  session-movable expected value this plan's own validation rule forbids; both literals
  become a derived check.
- **Four more Consumes gaps** (assumption#1-2, #1-3, #1-5, #1-6), the same family as rounds
  30 and 31. The sharpest: Phase 8's Produces block asserted its two `mode`-row shapes were
  "listed in Consumes above", and they were not. They are now.
- **Three pointers where a procedure belonged** (coldread#0-3, #0-9, #0-4): the local-jev
  alternative, the study fill, and the no-display stub's coverage move into `web-general`.
- **G14 is detection, not prevention** (coldread#0-1). Inspecting `executed_action` reads
  the field after the click. The three preventive fences now come first in the text, with
  the residual (`<button>` in a form is still clickable) stated rather than hidden.
- **Refuted** (assumption#1-1), the first since round 18: "no earlier phase produces the
  body string". Phase 3's Consumes block answers it four lines below the asserted line, and
  has since round 24 — at validation time the body is `tests/fixtures/claim-body.md`; at run
  time Phase 4 passes all three in memory. The seat read the opener and stopped.
- **Four to the owner** (coldread#0-0, #0-2, #0-7, #0-8): `web-chatgpt` as a non-jev route
  (settled by the owner 2026-09-23, carried by G15/G16); the poster image as the サムネ by
  definition, because verifying it depicts the video means main looking at an image; and
  `main_unread` / `no_foreign_api` as evidence of absence bounded by their instruments —
  there is no transcript of main's reads in this skill, and a log cannot show an unlogged
  call. Both limits are stated in the plan's own text.

Plan 2,974 → 3,102 lines.

## Round 33 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 33: 22 findings (coldread=7, assumption=7, attacker=5, citation=2, outside=1), 22 without disposition — NOT ZERO. DO NOT STOP`

codex 4/5 seats + chatgpt `outside`, holes none, refuted 0. Dispositions: 22 folded,
0 refuted, 0 owner. Every finding was verified against a primary source — the plan's own
text, `run.py`, `gate.py`, the shelf row, or the decisions ledger — before it was recorded.

- **One incomplete fix of mine from round 32, counted four times.** Round 32 corrected
  Phase 2's Produces line to nine row fields and left every other place counting five or
  six. Phase 2's Acceptance now requires **seven** new fields on an `active` row and names
  `query-url-alt` among them; `community-x` carries all nine. The Validation's `need`
  tuple gains `query-url-alt`, and the field's own bullet now states that the key is
  written on every active row, `null` where there is no second template — the check tests
  key presence, so a row that merely omitted it would pass no check and raise at dispatch.
  Phase 7's SKILL.md edit documents all nine by name instead of six.
- **`query-url-alt` was declared and never read.** Phase 4's Consumes listed it; no step
  used it. New step 3b: when the dedup leaves zero candidates and the alt is non-null,
  steps 1–3 run once more with it, logged like any other jev call, never a third time.
  Without it `web-general`'s alt — the one Phase 2 appends `+site%3A<domain>` to — existed
  for `measure.py` alone and never for a run.
- **The comment that claimed to pause a script.** The worst defect in the round. Phase 8's
  `run_side` carried a comment saying "the script pauses here and main does the work"; a
  comment pauses nothing, and the body ran inside `$( )` besides, so there was no moment
  at which main could write a study guide into a run whose id had not been printed yet.
  Split into `run_side_a` (ends at `rank`, prints the run id) and `run_side_b` (starts at
  `qa`), with the fill standing between two commands. `run_side_b` derives the language the
  way `gate.py` does (`_run_lang` at 666-671 → `shelf.detect_lang`), and exits 3 with
  `STUDY-FILL-NEEDED` / `STUDY-UNFILLED` on an empty file or a surviving `{{` placeholder.
  Both guards are `if` statements: a failing `&&` list is itself a non-zero command
  under `set -e`.
- **A fabricated clone url — the quoted-facts rule broken a second time.** The local-jev
  alternative told the executor to `git clone https://github.com/SargeDev/jev-shim` and
  cited shelf row `r-20260922-exsource-jev-hf-001` as naming it. Read 2026-09-24, that row
  carries `source-urls: ["https://huggingface.co/openjev/openjev"]` and names no GitHub
  repo; `SargeDev` is the org of row `-hf-004`'s `jev-gate-student-b`, and the two were
  conflated. Step 1 now clones the artefact the row names, with `git lfs install` first
  (without it the bf16 weights arrive as pointer files), and quotes the row's own recorded
  clone path as the evidence. Step 4 dropped its claim that `preflight`'s first-run line
  names a base url — Phase 1's contract says that line prints which key **name** and which
  key **source** were used — and reads the endpoint off `jev config` instead.
- **A fallback that broke the frame.** "A `bind: jev` row must ship before `jevworker.py`
  is ready → set the row's `bind` back to `web`" sends the row to grok through
  `effective_bind()`, and `out_of_scope` bars 「codexとgrokを検索役に戻すこと」 — the slot
  bars the move, not only the end state. The row is stubbed instead, `bind: jev` left as
  it is, which is the mechanism Phase 2 already uses on `community-reddit`.
- **Two acceptances the live web could fail for reasons the code is not responsible for.**
  Phase 4's Acceptance is now two parts: shape decided deterministically by a fixture test
  that monkeypatches the browser call and asserts exactly what the live check asserts, and
  movement decided live. An empty live result twice passes on the fixture arm with
  `LIVE-EMPTY` recorded, and does not escalate. Phase 7's zero-adopted case gets the two
  causes it actually has — every doc `seen-in-shelf` (re-run with a question no shelf run
  has used) or every doc grade C (re-run with `--classes literature,code-github`) — and is
  a hole only after both.
- **The untested body-reading branch.** `merge.cluster` resolves each `material.body`
  against the fixture run's material dir and nothing created files there, so stage 3's
  second call — the one branch that reads a body, and the reason Phase 4 persists anything
  — was never exercised by the phase that owns it. Stage 3 now states that an unresolvable
  body is not an error (the pair is re-asked on the claim spans alone, `read-body: false`
  on the evidence row), and Phase 6 gains a `merge-bodies` fixture directory the Validation
  plants before calling `cluster`.
- **A check that deleted what it should have failed on.** `got &= {…}` masked the parsed
  `mode` tokens against the known vocabulary, so a cell reading `wave0 x-session x-headed`
  plus any extra word passed both report checks. Replaced by a subset test that names the
  unknown tokens.
- **Three interface contradictions.** `row["storage-state"]` was subscripted on rows where
  Phase 2 leaves the key **absent** (now `row.get`, like `headed`); the payload's
  "required top-level keys exactly" contradicted the `skip-reason` Phase 8 reads
  (`d-ah-20260916-005`, quoted, makes the four required and the rest optional); and
  `merged-from` / `merged-into` were attributed to Phase 4 when Phase 6 writes them and
  Phase 7 carries them.
- **Two producers named rather than implied.** `master` is not in Phase 7's widening
  because `run.py:1624` already copies it (`"master": doc.get("master"),`, read
  2026-09-24); the adopted row's shape is no phase's Produces and is no longer claimed as
  one — `adopt` builds it at `run.py:2298-2320` with `class`, `master` and `source-urls`,
  untouched by this plan.
- **The `outside` seat corroborated rather than found.** Its 2024
  `microsoft/playwright-python#2405` evidence is the source G20 already cites, with the
  same caveat the plan already carries. No edit.

Plan 3,102 → 3,292 lines.

## Round 34 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 34: 22 findings (coldread=8, assumption=3, attacker=6, citation=5, outside=0), 22 without disposition — NOT ZERO. DO NOT STOP`

codex 4/5 seats + chatgpt `outside`, holes none, refuted 0. Dispositions: 21 folded,
0 refuted, 1 owner. The last round dispatched cold: seats' codex resume was wired
mid-round (commit `90e5458c`, 2026-09-24), so round 35 is the first resumed one.

- **My round-33 fix only moved the problem.** Splitting `run_side` into two functions does
  not create a stop while both halves sit in one fenced block — an executor pasting it
  runs `run_side_b` at once and gets `STUDY-FILL-NEEDED`. Phase 8's Validation is now
  **two blocks**: the first ends after the two `run_side_a` calls and writes the two run
  ids and the two study-guide paths to `~/.local/state/exsource/compare-ids.json`, the
  prose between them is main's fill, and the second reads the ids back by name. A file and
  not a listing, so "never the newest dir under `runs/`" still holds.
- **The source was readable all along.** The shelf row's `path` points at a clone of
  `openjev/openjev` **on this machine**, so `serve/SERVE.md` could have been read during
  planning and my sentence that a direct GET was the only route to it was false. Read
  2026-09-24, the plan now carries its two launch commands verbatim, its pinned versions,
  and its "on one H100 with online FP8 quantization". SERVE.md's own download step is
  `hf download`, which G1 bars, so step 1's `git clone` is named as the permitted route to
  the same bytes. The placeholder is gone: the helper binds `--host 127.0.0.1 --port
  3000`, so step 3 exports `http://127.0.0.1:3000`.
- **A promised fence that was never built.** G14 names three preventives and the third is
  G18's clone dropping `submit` from the clickable `type` list — but the install block
  listed three edits and none was that one. It now says **four**, names the edit, and
  verifies it after the build with greps anchored on the brackets, because
  `dist/navigate.js:161` holds a different list that also begins `"submit", "button",
  "checkbox", "radio"` and an unanchored grep would fail every correct patch.
- **A fallback that made the run unable to prove its own criterion.** "More than 400 pairs
  → tighten the block to same-row pairs only" removes every cross-source comparison, and
  done_criteria (1) *is* a cross-source fold. The cap now keeps the 400 pairs with the
  highest title-token overlap, cross-source first.
- **An acceptance clause the command never checked.** Phase 4's Acceptance named
  `api-calls.jsonl` and the validation never read it, so `PHASE4-PASS` could print over
  material an earlier run left. It now requires a `jev-browser` line with `"exit": 0`, and
  the movement clause is rewritten to what a run produces whatever the search returns (the
  logged call and the list page's `list.jpg`), which also removes the contradiction with
  the `LIVE-EMPTY` branch.
- **Two checks that fail a correct machine.** The G3 key check required every `KEY_NAMES`
  entry non-empty, but `worker_env` exports only a key found in the calling shell — on the
  keychain configuration Phase 1's own Escalation recommends, the fence failed. It now
  branches on the key's source and prints which arm ran. And `PLANDIR` derived from
  `dirname "$0"`, which in an interactive shell is the shell.
- **A live expectation that could fail correct code.** Phase 6's three-survivor
  expectation turns on one live `jev match` answer. The Acceptance is split by decider:
  code (stages 1 and 2, no jev call) enforced always, judgement enforced deterministically
  in `test_merge.py` with `jev match` stubbed at each of its three decisions, and the live
  check reporting `MERGE-LIVE-UNCERTAIN` on stderr instead of failing.
- **Three interface gaps.** The nine row fields are now a three-row table by status;
  metric 2 had two sources (`merge.json`'s `docs` vs `new.json`) and `new.json` is right;
  the dispatch record's outer object is declared where Phase 8 reads it
  (`dispatch.py:606-618`, read 2026-09-24), with the worker's payload nested under
  `payload`.
- **The third citation defect in three rounds.** The sentence attributed to
  `d-ah-20260916-005` is `docs/STATUS.md`'s summary of it, not the unit's words. The unit
  itself is better evidence: it lists `skip-reason` among the keys that "stay in the schema
  as optional", so this plan does not invent that key, it is the first thing to write it.
  `run.py` line numbers corrected too: keying loop at 1606, key at 1607, item literal
  1615-1631.
- **Owner (1).** The form-`<button>` residual: G18's edit removes `input type="submit"`,
  but a `<button>` stays clickable by tag (`dist/navigate.js:157`) and a blanket rule
  would take away the next-page and load-more controls browsing depends on. G14 states it
  as a residual; narrowing it further is the owner's call.

Plan 3,292 → 3,476 lines.

## Round 35 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 35: 20 findings (coldread=9, assumption=2,
attacker=5, citation=4, outside=0), 20 without disposition — NOT ZERO. DO NOT STOP`

The **first resumed round**. `rounds.py run` printed `round 35: resumed assumption,
attacker, citation, coldread | cold outside (runtime chatgpt is not resumable)` — the
codex `resume` wiring (commit `90e5458c`) working live, and the first round in this audit
where four of five seats carried their own history instead of re-reading the plan.

Seats: coldread, assumption, attacker, citation (codex, resumed), outside (chatgpt, cold).
Disposition: 19 folded, 1 owner.

Twenty findings over fourteen distinct defects; four of the five seats landed on the same
`vllm serve` line, which is what a plan looks like when one block is wrong in three ways
at once.

**My own round-34 edits, wrong in three places.**

- The local-jev block I filled from SERVE.md still carried `<model dir>` in both commands
  while step 1 fixes the clone at `~/.local/src/openjev` — a placeholder introduced by the
  edit that removed the last one. Resolved in both lines.
- `vllm serve` is a **foreground** server. Run as SERVE.md prints the two commands, the
  helper line is never reached and no endpoint exists. Both servers now background with
  their own log, each followed by a TCP connect wait. The wait is a socket connect, not an
  HTTP GET: G1 bars `curl` and direct GET and the plan does not reopen that door for its
  own loopback.
- **The citation defect, fourth round running.** I wrote that step 1's `git clone` is "how
  the shelf row's own smoke got them" — the weight bytes. It is not. Measured in the clone
  2026-09-24: all twelve `model-0000N-of-00012.safetensors` are 135 bytes, git-lfs pointer
  v1, and the row's `smoke.log` reads `ran: head -n 40 README.md`. That smoke read the
  card and never a weight byte. The false clause is struck and the measured facts stand in
  its place as the reason `git lfs install` is not optional.

**The two that change what the plan does.**

- **A keychain-only machine passes the G3 fence and can run nothing.** My round-34 fix
  taught the fence to accept a key stored by `jev auth`. But `dist/provider.js:18` throws
  `JEV_PROVIDER=typesafe but TYPESAFE_API_KEY is not set.` and `dist/cli.js:62` states
  `Environment: TYPESAFE_API_KEY required`. The `jev` CLI resolves the keychain itself;
  jev-browser does not, and this plan's workers are jev-browser. The worst shape a
  preflight can let through: every `jev` call passes, every browser call fails. `preflight`
  now blocks it with the remedy, and the fence is one arm again. **Recorded as `owner`**,
  because the alternative — `worker_env` reading the key out of the keychain into the child
  environment — moves a stored secret without the owner in the loop, and that is not the
  planner's call. Not live here: `jev auth status` reads `typesafe env` on this machine.
- **The Apple-silicon fallback was a name, not a procedure.** It pointed at
  `openjev-MLX` and stopped, which on the owner's Mac means the local alternative ends in
  a stop. The procedure was in the clone all along: `helper/shim_mlx.py`, "the frozen
  helper (shim.py, sha 81a22f1b…) served over an MLX model on this Mac instead of vLLM",
  with its own Run line and a `--selfcheck` that "renders + scores one fixed question".
  Written out with paths resolved. With the limit that decides where it may be used: both
  MLX builds are "text only … No screenshot input in this build" (README.md's Formats
  table) and `shim_mlx.py` asserts it, so it serves Phase 6's `jev match` and **not** Phase
  4's browsing, which sends the page screenshot the vLLM recipe's
  `--limit-mm-per-prompt '{"image":1}'` is there for.

**Four defects of the ordinary kind.**

- The partner row shape omitted `record` while Phase 4 step 4 reads `row["record"]` on
  every chase — a `KeyError` on the first partner. And the partner validation tested
  `r.get(k) is not None`, which passes an absent key: exactly the shape that crashes.
  Both fixed; `record` is now written on every active and partner row.
- Phase 4's Acceptance named two artefacts a run always produces and the Validation tested
  one. `list.jpg` is now asserted by glob, and the check is split into an `always` arm and
  a `found` arm so an empty search prints `SMOKE-EMPTY` — the LIVE-EMPTY branch's visible
  condition — while `SMOKE-FAIL` means only a defect.
- `merge.cluster` returns the objects it was handed, **mutated in place** (Phase 7 depends
  on it). So the order-stability check re-clustered already-merged documents. It now loads
  the fixture fresh. And `stable` moved from the enforced group to the reported one: each
  direction makes its own stage-3 `jev match` call, so a model answering `same` one way and
  `unclear` the other fails an implementation that is perfectly order-stable. Stability is
  now asserted in `test_merge.py` under each of the three stubbed decisions, where it is
  decidable.
- Two branches recorded facts into `merge.json` in shapes the file does not declare
  (`capped`, `skipped: cjk`), and one wrote `$(date +%F)` inside a JSON **value**, where no
  shell expands it. Both keys are declared in Produces — `capped` at the top level,
  `skipped` on the cluster entry, since CJK skipping is per cluster — Phase 7's writer now
  carries the file's keys through, and the stub is set by a python heredoc.

**Found by my own pass, not by a seat**: `<slug>` was used in five paths across Phase 4
and defined nowhere — a path component left to the executor. Defined where the material
tree is declared, readable plus a six-hex digest of text and lang, so two queries differing
only in language or past the 40th character cannot overwrite each other's `list.jpg`.

Also mechanical, everywhere: `| grep -qx TOKEN` consumes the pipe, so the one line saying
which arm failed never reaches the executor, and the failing `&&` list then ends the script
under `set -e` having printed nothing. All eleven Validation gates now read
`| tee /dev/stderr | grep -qx TOKEN`.

Checked after the edits: no placeholder pattern in the file, and all seven embedded python
heredoc blocks compile.

Plan 3,476 → 3,633 lines.

## Round 36 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 36: 20 findings (coldread=7, assumption=2,
attacker=4, citation=7, outside=0), 20 without disposition — NOT ZERO. DO NOT STOP`

`round 36: resumed assumption, attacker, citation, coldread | cold outside (runtime
chatgpt is not resumable)`

Five seats, four of them resumed. 20 findings over 11 distinct defects; `outside` returned
zero for the second round. Eight of the eleven were introduced by round 35's own edits —
the local-jev rewrite alone produced six of them. 20 folded, 0 refuted, 0 owner.

**Reachability, not prose.** Four defects made a written procedure unrunnable.
Both readiness `until` loops were unbounded and ignored a dead process, so a failed launch
hung instead of reaching the abandonment sentence written directly below it; replaced with
a `wait_port` bounded on `kill -0` and a deadline, every condition inside an `if` (which
`set -e` exempts), all three arms measured live. The MLX **serving** form was described as
the self-check "with `--port 3000` in place of `--selfcheck`" — dropping the flag falls
through to `shim.ThreadingHTTPServer(...).serve_forever()` (`shim_mlx.py:51`), a
foreground server, so it is now its own backgrounded command with its own wait. `ROW_ID`
was bound nowhere; the variable is gone, and the stub command now selects every active
`bind: jev` row by its fields, which is the true scope of a `jevworker.py` that does not
import. Phase 4's `grep -qx SMOKE-OK` failed on `SMOKE-EMPTY` — an outcome the branch
below it explicitly accepts — and the failing list ended the script under `set -e`; that
Validation now captures into a variable and branches with `case`.

**The keyless route could not reach itself.** The first trigger of Phase 1's local
alternative is "the owner does not want a hosted key at all", but round 35's own preflight
fix blocks every environment with no `KEY_NAMES` name set, and `provider.js:18` throws
whichever endpoint jev-browser is pointed at. Step 3 now exports a non-secret literal
placeholder, sourced from `shim.py:20` (its comment names it "what the TypeSafe SDK sends
as TYPESAFE_API_KEY"), the two conditional guards at `shim.py:288` / `:330`, and SERVE.md's
"**When it is empty or unset there is no check at all.**" Valid only while
`TYPESAFE_BASE_URL` is loopback; a `401` means the base url was lost, not that a key was
wrong.

**A half-alternative, again.** The Apple-silicon paragraph pointed a browsing-side 429 at
"the entry below it" — two shelf rows named and no procedure, which is the shape this
plan's own rule rejects and which round 35 had just fixed once. Checked both rows'
`claim`: `-hf-004` is a Qwen2.5-0.5B yes/no **text** judge, and `-hf-005`'s published
contract validates `id/group_id/state/instructions/primitive/criteria` with no image
field. Neither can take the screenshot Phase 4 sends, so both are now recorded as
**rejected for Phase 4**. The browsing-side ceiling gets a real alternative instead:
`EXSOURCE_PARALLEL=1` (`run.py:1354`, `DEFAULT_PARALLEL = 4` at `run.py:28`), whose
`_run_jobs` takes a fully sequential branch at 1 (`run.py:1205`).

**Interfaces.** `merge.cluster` now returns `tuple[list[dict], dict]`: round 35 added a
top-level `capped` to `merge.json` with no value to carry it, the cap being a property of
the wave and of no document. Three call sites updated. `merge.report`'s declared entry
shape gained the optional `skipped: "cjk"`, since `merge.json`'s `clusters` value **is**
that list and a key the shape described but the producer never emitted was a key nothing
wrote.

**Citations.** Three corrections to my own sentences, verified line by line.
"verbatim but for the four deviations" was wrong: the block also turns SERVE.md:51's
`python` into `python3` and adds two setup lines — now five, each named. "No endpoint comes
into existence" was wrong: vLLM's endpoint on 8000 does come up; the helper on 3000, the
one step 3 exports, does not. And "`SHIM_POOL=16` … setting it is how the measured numbers
stop applying" was wrong at `shim.py:283`, `int(os.environ.get("SHIM_POOL", "16"))` — 16 is
the file's own default and setting it changes nothing.

Verified after the edits: no placeholder patterns, all 7 embedded python heredoc blocks
compile, all 16 fenced bash blocks pass `bash -n`, and `wait_port`'s three arms measured.

Plan 3,633 → 3,750 lines.

## Round 37 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 37: 18 findings (coldread=5, assumption=3,
attacker=5, citation=4, outside=1), 18 without disposition — NOT ZERO. DO NOT STOP`

`round 37: resumed assumption, attacker, citation, coldread | cold outside (runtime
chatgpt is not resumable)`

18 findings over 9 distinct defects, 17 folded and 1 refuted. **Every one of round 36's
own fixes produced a finding here** — the port waiter, the MLX serving block, the merge
`skipped` key, the stub command, the `SMOKE-EMPTY` branch, the placeholder key and the
image claim. That is the clearest measurement yet of the loop's actual shape: what
converges is the text, and each correction opens the ground under itself.

**The waiter accepted a stale server.** `wait_port` tested the connect before it tested
the PID, so a port something else already held made it succeed on the first pass and a
launch that died a second later was reported ready. Added `port_free`, which refuses to
start onto a held port, and reordered the loop to check liveness first. Reproduced the old
behaviour live: stale listener plus an exited PID was accepted; the new order prints
`LOCAL-JEV-DEAD`.

**The keyless route had no way to fail.** "If the launch fails the hosted endpoint stands"
is unfollowable when the executor came here *because there is no hosted key*. The
abandonment sentence now splits by trigger: a rate ceiling or 429 falls back, and the
keyless case is a gate that reports the failing token and both logs and waits. It is the
one failed alternative in the plan with no second alternative, and it says so.

**One base url could not serve two sides.** Round 36 gave Apple silicon a merge-only local
route, but step 3 exports `TYPESAFE_BASE_URL`, which `worker_env` hands to every worker —
so that arm would have sent Phase 4's screenshot call to a text-only shim. `worker_env`
gained `base_url`, `jevenv` gained `merge_base_url()` reading
`EXSOURCE_JEV_MERGE_BASE_URL`, Phase 6's stage 3 is the one call site that passes it, and
the MLX arm exports that variable instead so browsing stays hosted.

**The finding was right and its remedy was wrong.** Four seats said the stub command
leaves `partner` jev rows runnable and should stub them too. Stubbing them would do
nothing: `chase_prep` walks `to_dispatch` and reads the **naming** row's `chase`
(`run.py:1397-1402`), never the partner's status. Measured on today's table, the one
active that survives the jev stub and still names a jev partner is `web-chatgpt` (bind
`chatgpt`, wave 0); `shelf` names one too but is excluded by `effective_bind == "local"`
(`run.py:1402`). The command now clears `chase` on exactly those rows and prints what it
detached.

**Three more of mine.** `merge.report` had no carrier for the `skipped` key round 36 gave
it; the survivor now carries `merge-skipped` and `report` copies it. `PHASE4-PASS-EMPTY`
announced a pass on the first empty search although the branch requires a second query to
be empty too — it is now `PHASE4-EMPTY-RETRY` and the paragraph says it is not a pass.
And "Step 2 leaves `SHIM_TOKEN` unset" was false: omitting it from a command leaves an
exported value inherited and in force, the helper would check every request, and the
keyless placeholder would take `401` from the loopback shim itself. Both blocks now run
`unset SHIM_TOKEN`.

**Citation.** "No local artefact on the shelf takes an image" contradicted row `-hf-001`,
whose own claim says those implementations "accept screenshots" — which is exactly why the
vLLM recipe carries `--limit-mm-per-prompt '{"image":1}'`. Rewritten to the true scope: no
**Apple-silicon** artefact takes one.

**Refuted, 1.** `outside` returned its first finding in three rounds and it is
corroboration, not a defect: `playwright-python#2405`, the same issue number, the same
quoted phrase and the same 2024 caveat that G20 already carries verbatim. Nothing changed.

Verified after the edits: no placeholder patterns, 7 python heredocs compile, 16 fenced
bash blocks pass `bash -n`, and `port_free` / `wait_port` measured on all four arms.

Plan 3,750 → 3,849 lines.

## Round 38 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 38: 12 findings (coldread=4, assumption=1,
attacker=3, citation=4, outside=0), 12 without disposition — NOT ZERO. DO NOT STOP`

`round 38: resumed assumption, attacker, citation, coldread | cold outside (runtime
chatgpt is not resumable)`

12 findings over 8 distinct defects, all folded. The first real drop in volume — 20, 18,
12 — and the shape changed with it: five of the eight are the round-37 fixes being held to
their consequences rather than new ground.

**The endpoint split did not survive its own trigger.** Round 37 routed merge calls to the
MLX shim and left browsing hosted. Three seats pointed out together that hosted browsing
needs the hosted key, so on a Mac whose owner has none the arm cannot finish a run however
cleanly the shim starts. The arm now names which of the three triggers it serves — the two
rate ones, not the keyless one — and on that machine the gate applies **before** a launch
attempt rather than after one.

**Two round-37 additions had no test.** `base_url` and `merge_base_url()` were declared and
never exercised, so an implementation that accepted the argument and dropped it would have
printed `PHASE1-PASS` while sending every merge call to the hosted endpoint. Phase 1's
fence now tests both arms of each, comparing `TYPESAFE_BASE_URL` against the calling
shell's own value rather than against absence, because the vLLM route exports it. Phase 6's
Consumes, the plan's only caller, now names `merge_base_url`. And `merge-skipped` — round
37's carrier for the CJK skip — got a fixture: a fourth cluster, a CJK pair, asserted three
ways at once (the pair does not fold, the survivor carries the marker, `merge.report`
copied it), with no stub, because the condition that selects it is code and not a model
answer. Counts moved with it: eight docs, five survivors.

**The finding killed the mechanism, not the wording.** Round 37's `chase` detach breaks
`test_sources.py:63-64`, which asserts every `active` row carries a truthy `chase`, and the
predicate also caught `shelf`, which the adjacent prose claimed was excluded. Measuring the
real behaviour removed the need for any of it: `run_dispatch` calls
`subprocess.run(cmd, check=False, …)` and returns `{"ok": False, "hole": …}` when the
dispatch wrote no output (`run.py:603-618`). A chase that cannot run is already recorded
rather than fatal. The detach is deleted. The actives are still stubbed, because a
deliberate skip reads differently afterwards from a hole.

**Three more.** The keyless gate named `vllm.log`, which the MLX arm never writes — it now
names all three logs and which arm writes which. The `SMOKE-EMPTY` branch said "re-run the
same block", whose own query line would have rewritten `$QF` with the *first* phrasing; the
checker now goes to a file so it can be run twice, and the branch is a runnable block that
performs the second attempt and decides over both. And `EXSOURCE_PARALLEL=1` was claimed to
divide the peak by the row count: it takes the pool from four to one, so it divides by
four, the rows beyond the fourth having been queued behind the pool rather than in flight.

Verified after the edits: no placeholder patterns, 7 python heredocs compile, 16 fenced
bash blocks pass `bash -n`.

Plan 3,849 → 3,924 lines.

## Round 39 — 2026-09-24

`seats-rounds exsource-jev-a41e491b round 39: 10 findings (coldread=3, assumption=1,
attacker=3, citation=3, outside=0), 10 without disposition — NOT ZERO. DO NOT STOP`

`round 39: resumed assumption, attacker, citation, coldread | cold outside (runtime
chatgpt is not resumable)`

10 findings over **4** distinct defects, all folded, and all four are round 38's own edits
held to their consequences. Nothing new was found in the plan's substance this round;
every finding is about whether last round's fix actually binds. 20, 18, 12, 10.

**A check that enforced nothing.** `cjk-skipped` was computed into `checks` and added to
neither `CODE` nor `JUDGED`, so a run with no `merge-skipped` marker and no propagation to
`merge.report` still printed `MERGE-OK`. Four seats found the same line. It now sits in
`CODE`, where it belongs: G12's skip is selected by the row id or the codepoint share, so
it is decided without asking the model anything.

**The retry measured the first attempt.** The round-38 branch ran the second query into
the same `$SMOKE`, and `$CHK`'s `moved` arm reads that run's *cumulative*
`api-calls.jsonl` while its `listshot` arm globs that run's material tree — both already
satisfied by attempt one. A second attempt that never opened a browser would have printed
`SMOKE-EMPTY` and been counted as the confirmation the branch turns on. It now takes a new
run id from its own `run.py new`, and the `LIVE-EMPTY` note records both ids because the
two attempts no longer share a directory.

**A verdict that tested one thing.** The same block called itself a verdict over both
attempts and cased only on `$SECOND`. It now cases on `"$SMOKEOUT|$SECOND"`, both patterns
quoted so the separator is literal and not `case` alternation, which makes entering this
branch without a first `SMOKE-EMPTY` a failure rather than something the executor is
trusted to have checked. Four paths measured live.

**The empty string.** `merge_base_url()`'s declared contract is `None` for unset **or
empty**, and round 38's fence tested only unset and populated — a bare `os.environ.get()`
returning `""` would have passed it. The empty arm is added, with the reason on the line:
an exported-but-empty variable is how a shell leaves a name behind, and `""` as an
endpoint is a base url of nothing rather than a fallback to the hosted one.

Verified after the edits: 7 python heredocs compile, 16 fenced bash blocks pass `bash -n`,
and the `case` block's four paths measured.

Plan 3,924 → 3,946 lines.

## Round 40 — 2026-09-24 — converged

`seats-rounds exsource-jev-a41e491b round 40: 0 findings from all 5 seats (coldread=0,
assumption=0, attacker=0, citation=0, outside=0) — converged`

`round 40: resumed assumption, attacker, citation, coldread | cold outside (runtime
chatgpt is not resumable)`

`rounds.py count` exits 0. Four resumed seats — each carrying its own session since round
1 — and the cold `outside` seat returned nothing on the plan as it now stands. No finding
is without a disposition.

**The audit in total.** 40 rounds, **471 findings**: 456 folded, 4 refuted, 11 to the
owner. By seat: coldread 127, assumption 117, attacker 118, citation 99, outside 10.
Volume over the last five rounds: 20, 18, 12, 10, 0.

**What the trail shows.** The plan changed in substance many times and never because a
reviewer disliked how it read. The recurring failure was mine and it has one shape: a fix
that closes a hole and opens a smaller one under itself — a carrier declared with no
producer, a check computed into no enforced tuple, a retry that measured the attempt
before it, a waiter that accepted someone else's server. The last two rounds found nothing
else, which is why round 40 is credible rather than merely quiet: rounds 38 and 39 were
entirely the previous round's fixes being held to their consequences, and that supply ran
out.

**Still the owner's, carried out of the audit and into the final review** — 11 findings
dispositioned `owner`, of which four are live decisions and seven are settled or
structural and recorded for the record:

- `r35-citation-0` — the key's source. (A) as applied: the owner exports
  `TYPESAFE_API_KEY` in the shell that runs the run. (B) `worker_env` bridges a keychain
  key into the child environment. Visible condition: `jev auth status` printing
  `typesafe keychain` instead of `typesafe env`. Not live on this machine.
- `r30-coldread-0` — which column `compare.py` gates. The same-week baseline isolates the
  route; the historical column is the run `done_criteria` (4) names by id but ran fourteen
  classes fourteen days earlier. Changing which is gated changes what (4) means.
- `r32-coldread-2` — the video thumbnail. The plan takes the page's own poster image by
  definition, because confirming that an image depicts a video means looking at it, which
  `out_of_scope` bars. Owner's to overturn.
- `r34-coldread-2` — the residual against `out_of_scope`'s button clause. A form's
  `<button>` stays clickable by tag; narrowing it further would remove next-page and
  load-more. Stated honestly in G14 rather than papered over.
- Settled earlier and kept here as trail: `r18/r27/r28/r29-outside-0` (the X headed
  replay evidence, put to the owner twice and decided twice), `r32-coldread-0`
  (`web-chatgpt` under the jev-api-only constraint, settled 2026-09-23),
  `r32-coldread-7`/`-8` (what `main_unread` and `no_foreign_api` can and cannot see,
  now stated in the text).

**Not spent.** A fresh generation's first-pass zero is an owner-paid extra and was not
run. It is the owner's call whether to buy it.

Plan 3,946 lines. Audit closed at round 40.

## Owner decisions after convergence (2026-09-24)

The audit converged at round 40 with eleven findings carried to the owner. Four
were live; the owner is going through them one at a time.

### 1. `r35-citation-0` — the key's resting place → **A**

The question was whether `TYPESAFE_API_KEY` should keep coming from the process
environment (A) or be moved behind the `jev` CLI's keychain store (B).

Measured before the choice, 2026-09-24:

- `@jkudish/jev-browser` v0.4.1 reads the key **only from the environment**.
  `dist/provider.js:18` throws `JEV_PROVIDER=typesafe but TYPESAFE_API_KEY is
  not set.`; `dist/cli.js:62` documents `Environment: TYPESAFE_API_KEY required`.
  The keychain is resolved by the `jev` CLI, not by jev-browser.
- `jev auth status` reports `typesafe env …7701`, `store: macOS Keychain
  (service "jevctl")`.
- `security find-generic-password -s jevctl` reports the item could not be
  found: **there is no stored secret on this machine**. B would have to create
  one first, and the plan would then depend on a store that does not yet exist.
- Correction recorded: an earlier claim in this session that a keychain read
  needs a human present was wrong. macOS keychain items carry an ACL of trusted
  applications, and a binary in the ACL reads with no prompt while the login
  keychain is unlocked. The real difference between A and B is exposure width,
  not human presence — and that trade runs the other way from how this session
  first weighted it: B narrows exposure, A widens it.

Owner chose **A**. The plan keeps the environment route and states the
requirement at its source rather than inventing a store. No plan edit was
needed; Phase 1's fence already reads the key from the environment.

### 2. `r30-coldread-0` — which column `compare.py` gates → **C**

The question was whether the three frame metrics should be gated against the
same-week baseline (A), against the historical run (B), or split (C).

Measured before the choice, 2026-09-24, over `~/Projects/exsource-shelf`:

- `runs/r-20260917-attack-guards/question.json` carries **14 classes** and
  `since: 2025-09-17`.
- That run has **67 adopted rows** in the shelf's `rows/`: code-github 38,
  literature 11, hf 9, web-general 5, itch-io 3, chinese-juejin 1.
- The comparison run's three classes are literature, code-github and
  community-x. Overlap with the historical run: **49 rows** (literature 11 +
  code-github 38). **community-x has 0 rows** in the historical run.

The argument that decided it: `done_criteria` (4) says 「既存exsourceのrun」.
The same-week baseline is a run *this phase makes*, so gating only the baseline
gated a column the frame does not name.

Owner chose **C**. Six edits applied to Phase 8 and verified:

- `historical-gated` — `--historical` is now **required**, and its column is the
  **gated** one for metrics 5, 8 and 9. The row set is restricted to the classes
  read from the candidate run's own `question.json['classes']`; the block records
  the measured 67 rows / six classes / 49 restricted, and the column is labelled
  with both its date and its restriction.
- `verdict-split` — metrics 5, 8 and 9 gate against the restricted historical
  column; metrics 1, 3, 4 and 6 stay gated against the same-week baseline.
  `COMPARE FAIL <metric>` now names the metric **and the column it failed
  against**.
- `consumes-hist` — Consumes declares that the historical run's adopted rows come
  from the shelf's `rows/` via `rows_for_run` (`gate.py:117-126`) filtered by
  `class`, a different source from the run directory.
- `val-comment` — "the ungated historical column" → "the gated historical column".
- `acceptance-hist` — Acceptance says the third column is gated for metrics 5, 8
  and 9 and restricted to this comparison's classes.
- `baseline-note` — the paragraph explaining why the baseline is same-week now
  says why that is not in tension with gating the historical column: the two
  columns answer two different questions and the table carries both. The baseline
  isolates the route; the historical column answers 「既存のrunを上回ったか」.

Verification after the edits: 7 embedded python heredocs compile, 16 fenced bash
blocks pass `bash -n`, no occurrence of "ungated" remains, plan at 3,974 lines.

Items 3 (`r32-coldread-2`, the video thumbnail) and 4 (`r34-coldread-2`, the
residual against the button clause) are still with the owner.

## Frame replacement and the rewrite it forced (2026-09-25)

The 40-round convergence recorded above was against the **previous** frame. On 2026-09-24
the owner replaced `done_criteria` (「変えよう.私が実際にざっと検索してみる」), and the
grill round-trip that followed bred and resolved questions q54 through q71 (0 live, 71
total). On 2026-09-25 four more owner decisions landed and three of them moved a slot.
Everything in this section is therefore **outside** the audited state: the seats have not
seen any of it.

### The four decisions

1. **`q72`/`c` — how 「候補source軍24行が覆う」 is decided.** Not by machine. Measured
   2026-09-25: of the 24 rows, 11 name a domain in `route` and 13 do not, `web-general` and
   `web-chatgpt` among them, so a domain test reads either "everything is covered" (the 指摘
   file is empty forever) or "almost nothing is" (the denominator collapses to arXiv and
   GitHub). `owner-picks.json` therefore carries a **fourth** field per pick, the row id the
   owner expected to reach it, or the literal `none`. `done_criteria` rewritten; a `row`
   value that is neither `none` nor an id in the table is an error (`BAD-ROW-ID`), never a
   silent `none`.
2. **`q72` — the video thumbnail, and where 「サムネ」 came from.** The owner never said it.
   `said #6` is 「本文取得や画像、動画取得までやらせる必要がある」; 「サムネ」 entered through
   the grill session's own reading #34 and was folded into the `constraint` text. In the plan
   it named nothing: the サムネ **was** the final-page `--screenshot`, which every candidate
   already gets, and the Validation only ever checked that file's existence. Its real work was
   negative — "do not download the video file". The owner dropped the word
   (「サムネは必要ないだろうな」) and named the right instrument
   (「youtubeは正直文字起こしで十分だと思う」). `constraint` rewritten to 「動画はurlとページ上
   の文字起こし」; Phase 4 now appends a transcript clause to every `jev-task-doc` and the
   transcript arrives in the same `<n>.md` payload. **Nothing asserts a transcript exists** —
   most video-bearing pages have none, and failing on their absence would fail correct
   behaviour.
3. **`q73`/`p` — no video source row comes back.** `video-youtube`'s recorded route is
   YouTube Data API v3 or `yt-dlp` and `video-bilibili`'s is `api.bilibili.com`; all three are
   G1-forbidden, and `d-ah-20260915-010` retired the rows on **redundancy**, not readability
   ("every project a video pointed at was already found by literature, web-general or
   code-github"), which a transcript does not change. Videos reach a run only as they are
   embedded in pages other rows open.
4. **`q74`/`e1` — x is the owner's, not a jev worker's.** `community-x` becomes a `stub`
   (`skip-reason: owner-supplies-x-leads`); the owner writes `runs/<run-id>/x-leads.json` and
   Phase 7's `chase_prep` folds each line into `community-x-chase`'s pointer file on wave 1.
   Correction recorded: I told the owner Reddit was browsed logged-out, and the plan says the
   opposite — `community-reddit` is a `stub` for a **network-level** block measured before any
   login state is consulted, plus a `t=` window too coarse for `{since}`. The owner's memory
   was right and my sentence was wrong.
   With no authenticated worker anywhere, `out_of_scope`'s 「ログインや投稿など状態を変える
   ボタン操作」 is satisfied **structurally**, so `r34-coldread-2` — the residual that a
   form's `<button>` stays clickable by tag at `dist/navigate.js:157` — was **withdrawn
   rather than answered**: there is no session a Like, Repost or Follow could act under.
5. **`q75`/`a` — no forked jev-browser.** Two patches were planned; `--storage-state` went
   with the session, leaving one line (dropping `"submit"` from the `typeAttr` list at
   `dist/navigate.js:159`) as the only reason to maintain a fork of a global npm install. The
   owner dropped the fork. G18 is now `npm i -g @jkudish/jev-browser@0.4.1` plus a version
   assertion read off the installed `package.json` — 0.4.1 has no `--version`.

### What changed in the plan

Header Input frame (all four slots, synced verbatim from `slots.py show` four times);
G14's three fences (the third is now "no worker is authenticated", which is the only one that
does not depend on a model obeying an instruction); G17 (rewritten, session apparatus gone);
G18 (rewritten, stock npm); G19 (`community-x` → `stub`); G20 (reduced to "every worker runs
headless", and **moved** — it had been sitting after `## Rejected alternatives`, outside the
Global Constraints section it belongs to); Phase 1 (clone/build/link replaced by one install
plus three checks; `jev_browser_accepts_storage_state` → `jev_browser_is_pinned`;
`worker_env` and `log_call` lose their `headed` parameter and field); Phase 2 (nine row
fields → seven, both SNS rows stubbed, `measure.py`'s `no-auth`/`no-display` verdicts and the
`community-x` exemption and escalation all gone); Phase 3 (`headed` parameter gone from both
jev entry points); Phase 4 (step 2 rewritten, steps' auth check removed, video material
rewritten to transcripts); Phase 6 (`merge-evidence` gains `stage` and `independent`, the
latter computed in code from the two bodies the function already holds — it is what
done_criteria (1) is decided on); Phase 7 (`chase_prep` gains the x-leads fold; the `headed`
branch and the storage-state justification removed; every "Phase 8's grok baseline"
justification restated as "any historical run in the shelf", which is what those gate checks
actually have to tolerate); **Phase 8 replaced entirely**, 692 lines → 352.

`compare.py` and its nine metrics, the same-week baseline run, the `mode` row and its
`x-headed`/`x-headless`/`x-absent` tokens, and `MERGEPROOF` are all gone; every reference to
them elsewhere in the plan was remapped or removed. `reference/sources.legacy.json` survives
as Phase 2's revert path only — no phase dispatches it. Six entries added to Rejected
alternatives, including the `seen-in-shelf` asymmetry that had already broken the old
criterion on measurement: a candidate run re-finding a historical document appends to that
run's existing row and creates none (`run.py:2244-2264`), while `gate.rows_for_run` counts
only rows carrying this run's id (`gate.py:115-126`), so the candidate was scored on novelty
and the historical column on totality.

### Corrections made while rewriting, each found by measurement

- The new Phase 8's Validation was written against a `run.py` CLI that does not exist and was
  corrected against the real one: `run.py new` takes no `--run` (the id is
  `f"r-{date.today()}-{args.target}"`, `run.py:1075-1076`, **local** date), `--classes`
  omitted already means every active row (`run.py:1085`), `run.py wave` takes no `--wave`, and
  `adopt` is called on **wave 01 only** — G13 makes not calling it on wave 00 the whole fence
  and `wave0_unadopted` BLOCKs a run that did.
- `reference/sources.json` is a JSON **list**, not `{"sources": [...]}`; a first draft of that
  block indexed the key and would have raised.
- A coverage walk found the gap `x-leads.json` had no intake at all: G17 promised Phase 4
  stated where it entered and no phase did. Closed in Phase 7's `chase_prep`.

### Verification after the rewrite

12 embedded python blocks compile under `textwrap.dedent` (the one exception is a
pre-existing loop-body excerpt containing `...`), 6 python heredocs inside bash blocks
compile, 14 fenced bash blocks pass `bash -n`, no placeholder pattern from grill-plan's list
occurs, plan at 3,582 lines.

## The 200-line phase cap, and the restructuring it forced (2026-09-25)

`rounds.py run` refused to dispatch round 41. The refusal is not about this plan's content:
`skills/seats/scripts/rounds.py` gained `PHASE_CAP = 200` and `oversized_phases()` on
2026-09-24 (commit `f7c3565f feat(seats): refuse a dispatch over a phase past the 200-line
cap`), a global gate raised before any seat starts, and `skills/grill-plan/SKILL.md:108`
names **`exsource-jev 804`** as one of the three drafts the cap was derived from. Its
docstring states the derivation: of every plan in `_dev/plan/`, "the twelve that converged
without pathology top out at a 172-line phase, and the three that did not start at 325."

The gate names two remedies and the draft took both, by one rule: **a runnable body becomes a
script the plan names and runs; a specification becomes a companion file the plan names and
reads; a phase is split only where it carries independently rejectable deliverables.**

**New companion directory `_dev/plan/exsource-jev/`** — every file plan-side, asserting
against the skill and never editing it:

- `checks/phase1.sh` `phase2.sh` `phase4.sh` `phase6.sh` `phase7.sh` `phase7b.sh` `phase8.sh`
  `install.sh` — the Validation bodies, each carrying the assertions and the "why it is shaped
  this way" prose that used to trail the command inside the phase. All pass `bash -n`.
- `local-jev.md` (Phase 1's local-serve procedure), `rows.md` (`measure.py` in full, the
  per-row `query-url` values), `worker.md` (the eight steps, `tools_list`, the visit record,
  the output contract, the fixture arm), `merge.md` (the four stages, `merge.json`,
  `merge.cluster`), `wiring.md` (run.py's seven edits, dispatch.py's three, `jevterms.py`,
  `gate.py`'s four checks, SKILL.md's clauses, `runhelp.py`), `verdict.md` (the owner's two
  file shapes, the coverage argument, the three `run.py` CLI facts, `verdict.py`'s CLI and the
  `verdict.json` shape).

**Phase 7 split into Phase 7 and Phase 7b**, the only phase that met the split criterion: the
wiring (run.py, dispatch.py, jevterms.py, runhelp.py, `SOURCES_PATH`, `test_wiring.py`, the
real-shelf smoke) is rejectable independently of the gate checks and the skill's own words.
The seam is the `gate.py all` call in the old check script. Phase 7 **Produces the smoke run's
id, printed as `SMOKE-RUN <id>`**, and Phase 7b **Consumes it as its Validation argument** —
`phase7b.sh <run-id>` — so nothing re-derives the id from the date, and Phase 7b's new
alternative (`PHASE7B-FAIL: no run <id> in <shelf>`) says to re-read the `SMOKE-RUN` line
rather than select the newest directory under `runs/`.

Two fixes fell out of the move rather than being sought:

- Phase 4's empty-search retry was an executor instruction; it is now mechanical, folded into
  `checks/phase4.sh` as a `case "$SMOKEOUT|$SECOND"` over the two runs, with the
  `PHASE4-PASS-FIXTURE-ARM` outcome writing its own `LIVE-EMPTY` line into the run's notes.
- Phase 6's "`material.body` is missing" alternative recorded `evidence: claims-only`, a key
  no `merge-evidence` row has. Corrected to `read-body: false`, the field the Produces shape
  declares — the two had disagreed since the shape gained its seventh field.

Also repaired: a half-sentence in Phase 1's `STRIP_KEYS` bullet, a stale `mode`-row comment in
`checks/phase1.sh` (G19 retired that row), four gate checks attributed to Phase 7 that are now
Phase 7b's (`exsource-jev.md:113`, `:569`, `merge.md`, `worker.md`), Phase 1's "the third
alternative below" (the local-jev entry is the fourth), and seven `§ "..."` pointers whose
quoted section names did not match the headings in the file they name.

**Phase sizes after**: 1=200, 2=200, 3=171, 4=200, 5=62, 6=200, 7=200, 7b=121, 8=200.
`rounds.oversized_phases(plan, 200)` returns `[]`. Plan 3,582 → 2,082 lines; nothing was
deleted, 1,500 lines moved into the twelve companion files.

### Verification after the cap restructuring

`bash -n` passes on all eight check scripts and on every fenced bash block in the plan and in
the six companion markdown files; every embedded python block compiles except the one
pre-existing loop-body excerpt; no placeholder pattern from grill-plan's list occurs; every
`_dev/plan/exsource-jev/...` path the plan names exists; every `§ "..."` pointer resolves to a
heading in the file it names; no `grep` in the plan or the scripts uses BSD-unsafe `\|`.

### Audit state

**Not audited.** `rounds.py count` last reported zero on round 40 against the previous frame.
The rewrite above touches G14, G17, G18, G19, G20, Phases 1, 2, 3, 4, 6, 7 and all of
Phase 8 — most of the plan — and the cap restructuring then moved 1,500 lines and split
Phase 7, so the same four seats plus `outside` are owed a round over the diff before this
draft can be called converged again. Round 41 is dispatched over that diff.

**Runtime**: the loop stays on codex. The owner granted grok on 2026-09-25 (「grokを使ってOK」)
and it is not being spent: the four seats hold 40 rounds of resumable session state, and
switching runtime forces the cold full-plan re-read that `resume` exists to remove (seats
`reference/rounds-resume.md`, measured 2026-09-02: resumed seats at about half fresh cost, a
resumed refuter at a fifth). The grant is held for a seat that has to be added cold, or for a
substitution run if codex goes down.

## Round 41 (2026-09-25) — the first round over the restructured draft

```
seats-rounds exsource-jev-a41e491b round 41: 21 findings (coldread=6, assumption=4,
attacker=7, citation=4, outside=0), 20 folded, 1 waiting on the owner
```

Twenty folded, one escalated. The shape of the round is worth recording: **fifteen of the
twenty-one are against the check scripts the cap restructuring created**, not against the
plan's prose. Lifting each Validation out of its phase turned a paragraph a reviewer could
only read into a command a reviewer could execute against `run.py`'s real CLI — and four
independent seats found that `checks/phase8.sh` could not run at all. That is the cap earning
its keep in the direction its docstring did not predict: it bought findings, and the findings
were true.

Every disposition below was verified against a primary source before it was recorded.

### Folded — the check scripts

- **`install.sh` looked for a `jevctl` executable** (coldread, attacker). Measured against the
  installed copy: `jevctl@0.2.3`'s `package.json` declares `"bin": {"jev": "dist/cli.js"}`;
  `command -v jevctl` exits 1, `command -v jev` resolves. The plan's own Global Constraints
  already said this. The loop now iterates `jev jev-browser`, with the measurement in the
  script's header, and `ALLOWED_BINARIES` narrowed from four names to
  `{jev-browser, jev, git}` in Phase 1, Phase 7b and Phase 8 — a fourth entry spelled `jevctl`
  could never match a logged `binary`.
- **`install.sh` read only `npm root -g`** (coldread, attacker, citation), so Phase 1's EACCES
  alternative — which installs under `~/.claude/skills/exsource/vendor` — would have failed a
  correct fallback. It now prefers that tree when it exists, which is also the tree
  `worker_env()` prepends to `PATH` on that arm, so the version read is the version that runs.
- **`phase8.sh` could be run exactly once** (coldread, assumption, attacker, citation).
  `cmd_new` dies `RUN-EXISTS <id>` on an existing run directory (`run.py:1079`), and the script
  always called `new`, so the two-stage validation the owner's files sit between could never
  resume. It is now two stages behind a `[ -d ]` selector: stage 1 creates the run and stops
  with `VERDICT-PENDING`, stage 2 resumes without repeating `new`.
- **`phase8.sh` called `run.py wave` twice in a row** (coldread, attacker ×2, citation).
  `cmd_wave` dies `QUERIES-MISSING waves/NN/queries.json` (`run.py:1259`); `new` writes wave
  00's, but wave 01's comes from `write-queries` → `jevterms.py` → `run.py queries`, none of
  which the script ran. It also skipped `write-order`, `rank` and `qa` entirely, so `adopt` had
  no ranking or explain sections and `gate.py all` could not pass. The sweep is now the full
  sequence, and the script's header names which `run.py` line requires each command.
- **`phase7.sh` printed `PHASE7-PASS` over an empty adoption** (attacker, citation).
  `run.py:2374` prints `ADOPT-NOTHING` and **returns 0**. Splitting Phase 7 had moved the
  adopted-row count into `phase7b.sh` under a `PHASE7B-FAIL` token, orphaning the
  `PHASE7-FAIL: <id> adopted no row` alternative Phase 7 still names with its two re-run
  recipes. `phase7.sh` now counts the rows itself and emits that exact token.
- **The smoke never exercised the study-guide clause** (coldread) the SKILL.md edit
  introduces. `phase7.sh` now asserts `explain.md` exists, every `claim:` line is non-empty,
  and no `claim:` line is a material path — the shape a main that read a body would have
  written. The prose cannot be checked; that property can.

### Folded — the plan

- **`source-urls` was a field no document has** (assumption), and this was the round's most
  serious finding. Phase 6's third independence test read "the two `source-urls` sets are
  disjoint", but `source-urls` is a shelf-**row** key — the one `sources_fetchable` joins on —
  and Phase 4 produces no such document field. The test would have compared two empty sets and
  answered `true` for **every** pair, satisfying done_criteria (1) without ever demonstrating
  it. Restated over what the function actually holds: `re.findall(r'https?://\S+')` over each
  body, `canon.key` on every hit, the two sets disjoint. `phase6.sh` now asserts
  `independent: true` on the stage-3 pair **and** `independent: false` on every stage-1 and
  stage-2 row, so a blanket-true implementation fails the phase.
- **Phase 7b's Consumes omitted `url`, `source` and `why`** (assumption) while its two checks
  read all three. Declared, each with what reads it.
- **`GENRE` was required by the script and declared nowhere** (assumption). Now in Phase 8's
  Consumes beside `Q` and `SINCE`, with its reason: `run.py new` requires `--genre` and this
  phase may not invent the answer.
- **`exsource-jev.verdict.md` was a Target no command checked** (attacker) — it is written
  after `phase8.sh` passes, so that script cannot see it. Added `checks/report.sh` as the
  second half of Phase 8's Validation. It decides the one property G6 actually asks of the
  report: that main **moved** strings rather than writing them — every url the report names is
  already in `verdict.json` or `table-gaps.json`, every gap's `why` appears byte-identical,
  all four check names are present.

### Waiting on the owner — the x-leads intake is unreachable

`coldread` asserted that `wiring.md`'s `if row["id"] == "community-x-chase" and wave_n == 1:`
can never be true. Measured against `run.py` and `reference/sources.json` on 2026-09-25, it is
true and worse than stated:

- `chase_prep`'s loop is `for row in to_dispatch:` (`run.py:1397`);
- `cmd_wave` `continue`s a **partner** before `to_dispatch` (`run.py:1283-1284`) and appends a
  **stub** to `skips` and `continue`s likewise;
- `community-x-chase` is `status: partner`, and Phase 2 makes `community-x` `status: stub`
  under G19.

So **no iteration of that loop corresponds to the x lane at all**, and the owner's
`x-leads.json` has no path into a run. That is G17 and the outcome sentence 「runはそれを手掛かり
として飲む」, so it is not a line fix, and one of the two survivable remedies would reopen G19 —
a constraint the owner ruled on 2026-09-25. Options and the visible condition go to the owner
before either is written into the draft (grill-plan, stage-asymmetric escalation).

### Verification after the round-41 fixes

All nine phases at or under the 200-line cap (`rounds.oversized_phases` returns `[]`); `bash
-n` passes on all nine check scripts and every fenced bash block; every python heredoc and
fenced python block compiles bar the one pre-existing loop-body excerpt; every
`_dev/plan/exsource-jev/...` path the plan names exists; every `§ "..."` pointer resolves to a
heading in the file it names; no placeholder pattern occurs.

### The escalation, answered (2026-09-25)

The owner chose **option A**: G19 stands unchanged — `community-x` stays a `stub`, no worker
opens an x page — and `run.py` gains the arm instead. Written into the draft as edits 3 and 4
of Phase 7 (now **eight** run.py edits, not seven), with the before/after in `wiring.md`
§ "run.py: the eight edits":

- **Edit 3**: the fold moves *out* of `chase_prep`'s loop and becomes a synthetic `lead_only`
  prep appended to `chase_prep` after it, for `community-x-chase`. `sid` is the partner's id
  and not `community-x`, because the documents were fetched by the partner and attributing
  them to a row that dispatched nothing would put a stub's id on every one of them in
  `new.json`.
- **Edit 4**, which the finding did not reach and the measurement did: the absorber at 1490
  *replaces* an existing `needs-chase` document per pointer, and an owner lead has none —
  nothing searched x — so edit 3 alone would run the chase and then discard its documents. For
  a `lead_only` prep each chase document is **appended** to `candidates` as a new
  `("community-x-chase", doc)` pair instead.

Both are now asserted rather than described. Phase 7's Acceptance gained the clause "an
`x-leads.json` planted before wave 1 reaches `new.json` as a document whose `source` is
`community-x-chase`"; `checks/phase7.sh` plants one and checks two arms — the pointer file
carries a `from-post: "owner"` entry (edit 3) **and** a document with that `source` is in
`new.json` (edit 4) — because edit 3 passing alone is exactly the failure edit 4 exists to
close. `test_wiring.py` asserts the same two over a `tmp_path` run with no candidates at all,
plus a third case with no `x-leads.json` proving an ordinary run is untouched.

## Round 42 (2026-09-25) — the restructured draft's scripts meet run.py

```
seats-rounds exsource-jev-a41e491b round 42: 24 findings (coldread=8, assumption=5,
attacker=6, citation=5, outside=0), 23 folded, 1 waiting on the owner
```

Four seats resumed (assumption, attacker, citation, coldread); `outside` was dispatched cold,
its runtime `chatgpt` not being resumable. It returned nothing for the second round running.

This round is almost entirely **findings against round 41's own fixes**. That is the expected
shape after the cap restructuring: round 41 turned prose into executable scripts, and round 42
is the first pass over scripts that had not yet been read against `run.py`'s real CLI.

**The two that would have made a done criterion unprovable.**

1. **`study_present` was masked by call order.** `phase7.sh` and `phase8.sh` ran `qa`
   immediately after `rank`. `gate.py`'s `_note` appends to `decisions` instead of `bad` once
   `qa.md` exists (`gate.py:748-753`), so the study-guide contract came back as a non-blocking
   decision every time and both phases passed without the work their SKILL.md edit requires.
   Both scripts now run `runhelp.py write-study` and then `gate.py check study_present`
   **between `rank` and `qa`**, `write-study` is specified in `wiring.md` and declared in Phase
   7's Produces, and both Validation paragraphs state the order. An earlier substitute of mine
   — an `explain.md` check — was dropped: it asserted against the wrong file.
2. **`independent-negative` was computed and never enforced.** `phase6.sh` derived it but left
   it out of both enforced tuples, so a merge implementation that answered `independent: true`
   for every pair still printed `MERGE-OK` — the same shape of hole as round 41's `source-urls`
   finding, one step further along. It is now in `CODE`.

**The placeholder four seats found independently.** Phase 8's second Validation command carried
an angle-bracketed run directory: a placeholder grill-plan forbids, shell redirection syntax,
and unavailable in any case because `phase8.sh`'s `RUN` does not outlive its subprocess.
`phase8.sh` now prints `VERDICT-RUN <path>` on its own last line — the handoff shape Phase 7
already used for `SMOKE-RUN` — and the plan names that line as the argument's source. The plan
and the whole companion tree are now free of angle-bracketed placeholders, checked by grep.

**The rest, folded.**
- `install.sh` selected a vendor tree for the version read but never put it on `PATH`, then
  verified only that *some* `jev` existed somewhere. Both fixed; a second loop now requires each
  resolved binary to sit under the same `ROOT` whose `package.json` was read. Verified by
  execution: it passes its three loops and stops only at `jevenv`, which Phase 1 creates.
- `phase8.sh` resumed on a bare `[ -d ]` test, conflating three situations and re-issuing
  `wave` — advancing a half-finished run rather than resuming it. It now checks the run is its
  own against `question.json` in the shapes `cmd_new` stored them, and refuses
  `VERDICT-HALFWAY` when `waves/00/new.json` already exists.
- `report.sh` checked only each gap's `why`, so a report that dropped the url and the site name
  passed. It now requires every gap whole, all four check names, the four counts, and every
  `missed` url.
- My own edit-4 snippet was wrong: it built `replaced` as `list(candidates) + [...]`, but
  `replaced` starts empty at `run.py:1522` and `candidates` is reassigned from it at `:1556`, so
  that form would have discarded every document the absorber had already replaced. `wiring.md`
  now appends after the loop.
- Phase 7's two re-run alternatives named flags a parameterless script could not accept. `Q` and
  `CLASSES` are now environment overrides, and both alternatives are env-prefixed invocations.
- The independence test's url regex did not strip trailing punctuation before `canon.key`, so
  one bare and one parenthesised citation of the same page looked disjoint — the wrong direction
  for a test that must not answer `true` too easily.
- Two interface declarations were missing: Phase 7 Consumes now declares `x-leads.json` with the
  owner as producer, and Phase 8 Consumes declares **all four** gate checks plus Phase 3's
  `claim_substantive`, which runs under `gate.py all` from the same `CHECKS` registry.
- `wiring.md` still carried a four-name allowlist including `jevctl` after the plan narrowed it
  to three. `jevctl` is a package, not an executable — its `package.json` declares
  `"bin": {"jev": …}` — so it could never appear in `api-calls.jsonl`.

**The cap, re-checked after all of it.** The edits pushed Phases 6, 7 and 8 back over 200 lines.
The fixture shape moved to `merge.md` § "The fixture, and what each cluster proves" and the five
reach tests to `verdict.md` § "The five reach tests"; the rest came off as deliberate deletions.
`rounds.oversized_phases(plan, 200)` returns `[]`. Phase sizes: 200, 200, 171, 200, 62, 199,
200, 124, 200.

### The one finding that is not mine to settle (2026-09-25)

`r42-coldread-6` is a **frame-level** split, so it is recorded `owner` and round 43 waits on it.
The plan's `x-leads.json` held an x **post** url as its example, and Phase 7's `lead_only` path
hands every lead url to a `jevworker`. A jev worker opening an x page is barred by out_of_scope
(「jevワーカーがxを閲覧すること」). But the outcome slot says 「そのurlが指す先の一次ソースはjev
ワーカーが閲覧・判断する」 — the primary source the url *points at*. For a bare post url those two
readings cannot both hold: reaching what it points at means opening the post.

Per grill-plan's invariant this goes back to grill as readings and is not settled here. The plan
meanwhile carries no x post url as an example.

### The frame-level split, answered (2026-09-27)

Put to the owner as three readings with the visible consequence of each. The owner chose **A**
(`said#37`): `x-leads.json` carries **the primary source each post points at**, never the post
url. `out_of_scope` is unchanged, and G17 becomes a property of the code rather than of the
owner's care — `run.py` dies `LEAD-X-URL <url>` at the fold when a lead's host is `x.com`,
`twitter.com` or `mobile.twitter.com` (leading `www.` removed, case-folded), the same hosts
`canon._x_id` recognises (`canon.py:87`, read 2026-09-27).

The host is tested and **not** `canon.key`, measured the same day:
`canon.key("https://x.com/someone")` is `x.com/someone` and only a `/status/<id>` url keys as
`x:<id>`, so a key test would have let a profile or search url through — the same shape of
too-easy test as round 41's `source-urls` and round 42's `independent-negative`.

What changed: G17's paragraph, Phase 7's Consumes and edit 3, Phase 8's `x-leads.json` bullet and
its second escalation, `wiring.md`'s edit-3 snippet (which gains `_lead_host`, `X_HOSTS` and the
`urlparse` import), and `verdict.md`'s shape and stub-row escalation. `phase7.sh` gained a
**negative arm asserted before the positive one**: an x-host lead is planted, `wave` must print
`LEAD-X-URL`, and the pointer file must then not exist — so a build that logged the complaint and
folded anyway still fails. The cap holds: 200, 200, 171, 200, 62, 199, 200, 124, 200.

Two consequences are now stated rather than left implicit: the owner does two things per post
(read it, then open what it links), and the run keeps no record of which post a lead came from —
`from-post` is the literal string `owner`, not a url.

## Round 43 (2026-09-27) — the first round `outside` answered

```
seats-rounds exsource-jev-a41e491b round 43: 23 findings (coldread=6, assumption=4,
attacker=7, citation=5, outside=1), 22 folded, 1 refuted
```

**The finding that would have failed on the first run.** `citation-0`: the x-host refusal arm I
added to `phase7.sh` sat *before* `run.py queries --wave 01`, and `cmd_wave` dies
`QUERIES-MISSING waves/01/queries.json` at `run.py:1259` before it reaches any fold — so the arm
was passing on the wrong exception and the guard was never exercised. Two changes came out of it.
The arm moved after `run.py queries`. And the **guard itself moved to the top of `cmd_wave`**,
right after that same `QUERIES-MISSING` return, so a refused lead dies before `load_sources()` and
before a wave of workers is dispatched — at the fold, the Validation's six planted forms would have
meant six paid wave dispatches.

**The handoff I invented in round 42 was not a handoff.** Four seats had asked for the `<run-dir>`
placeholder to go; I replaced it with `phase8.sh` printing `VERDICT-RUN <path>` and the plan naming
`"$RD"`. Round 43 pointed out that **a child script cannot assign a variable in its caller's
shell**, so the second Validation command still had no runnable argument — and, separately, that
printing the line after `VERDICT-OK` falsified the "last line" contract the plan and the script
header both stated. Both are gone: the report stage is now **the same script**,
`phase8.sh --report <path>`, which re-resolves the run directory and `exec`s `report.sh`. The
resolver also closes a case no seat had reached: the run id is a function of the day `new` ran, so
a report written the next day would have pointed at a directory that does not exist. It now prefers
today's id, falls back to the single existing run for that target, and errors `VERDICT-AMBIGUOUS`
naming the candidates when there are several.

**The vacuous-`all` shape, third round running.** `attacker-4`: `independent-negative` used `all()`
over a possibly-empty sequence, so an implementation writing no stage-1/2 evidence row satisfied it
without evidence. The arm now requires the rows to exist first. This is the same defect as round
41's `source-urls` and round 42's unenforced tuple, one step further in each time; it is worth
naming as a pattern — **every assertion in this plan's checkers has to be read for what makes it
answer `true` most cheaply.**

**A real hole in the guard I had just written.** `citation-2`: `_lead_host` stripped a leading
`www.` but not a trailing FQDN dot, so `https://x.com./p` passed straight through. It now reads
`hostname` (not `netloc`, which carries `user@` and `:port`), lower-cases, strips the trailing dot,
then strips `www.`, in that order. `phase7.sh` loops over six forms — three hostnames, a `www.`
prefix, an upper-case spelling, a trailing dot — and per form asserts **exit status 2**, the token
on stdout, and the pointer file's absence (`attacker-5`: the old arm grepped a pipeline and never
looked at the status).

**`report.sh` was measuring almost nothing.** Name presence let a report marking every verdict
`FAIL` pass (`coldread-3`); bare numeric substrings let one incidental digit satisfy several counts,
so a report stating neither `graded` nor `reached` passed (`coldread-4`, `attacker-3`). Each check
must now be named on a line that also states its verdict, with the expected polarity read from
`verdict.json`; each count must appear on a line that labels it.

**The rest, folded.** The halfway branch offered two manual choices with no selecting condition and
now prints one runnable recovery (`coldread-2`, `attacker-2`). `write-study`'s inputs were declared
(`assumption-0`), and `phase8.sh` now fills and asserts the study guide on **wave 00 too**, which is
what the plan claimed (`assumption-3`). `merge.md` still applied `canon.key` to raw regex hits after
the plan's punctuation fix (`citation-1`).

**The placeholder my own cap work created.** `coldread-5`: moving the fixture out of Phase 6 to fit
the 200-line cap, I replaced a concrete shape with `<eight docs across four clusters>`. The eight
documents are now written out in full in `merge.md`, JSON-valid, with `expect` naming every outcome
by url and the eight body filenames listed. Extraction does not license a vaguer spec. Writing them
out surfaced one more thing no seat had asked for: the fixture now carries **two** pointers at the
same primary, and `phase6.sh` gained `pointer-folds-both`, because a fold that *assigns*
`merged-from` per pointer instead of appending passes the single-pointer assertion while silently
losing a key — and Phase 8's reach test (d) reads `merged-from`, so a lost key is a pick the run
reached being scored as missed.

**`outside`'s one row, refuted as a plan finding and kept as corroboration.** It cites a 2024
Playwright-Python issue in which a Twitter storage state captured headed fails when loaded headless.
The evidence is sound but there is nothing in this plan for it to apply to: G17 retired the login
route on the owner's 2026-09-25 ruling, G20 retired headed mode with it, and no storage state or
authenticated worker exists anywhere in the plan. Recorded as corroboration of that ruling, with no
plan change.

The cap holds: 200, 200, 171, 200, 62, 199, 197, 124, 201. Full sweep clean — `bash -n`, every
heredoc and python fence compiling, the fixture JSON parsing, `§` pointers, named paths, placeholder
scan, phase cap.

## Round 44 (2026-09-27) — the assertions that answer true too cheaply, again

```
seats-rounds exsource-jev-a41e491b round 44: 18 findings (coldread=6, assumption=3, attacker=7,
citation=2, outside=0), 18 without disposition — NOT ZERO. DO NOT STOP
```

All 18 folded, in eight groups. Round 43 fixed six assertions and round 44 found that four of the
six were still satisfiable without the work they name. That is the third consecutive round with
the same shape, and it is now the audit's standing lesson: **every assertion in this plan's
checkers has to be read for what makes it answer `true` most cheaply**, not for what it says.

**The inert wave-00 study block** (`coldread-1`, `attacker-2`, `citation-0`). Round 43 added
`runhelp.py write-study --wave 00` and a `study_present` check after wave 00's rank, on the
argument that the check is run-level and wave 00's skeleton would otherwise go unfilled. Both
halves are contradicted by the source, read 2026-09-27: `write_study` begins `if wave_n == 0:
return` (`run.py:883-884`), so there is no wave-00 skeleton at all, and `check_study_present`
begins `if wave_int(wave) < 1: continue` (`gate.py:739-740`), so a wave-00 assertion checks
nothing and prints `PASS waves 0`. The block is gone, a comment carrying both citations stands in
its place, the plan's Validation says wave 01 only, and `verdict.md` gained "The study guide: wave
01 only, and two assertions the gate does not make".

**`PASS` read as `PASS waves [1-9]`** (`attacker-3`, and the same tightening in both scripts).
`check_study_present` returns `PASS, f"waves {checked}"` (`gate.py:774`) and `checked` counts only
waves that are at least 1, hold one non-word-only document and are ranked (`:739-744`) — so a bare
`grep '^PASS'` calls a pass over zero waves a pass. Both `phase7.sh` and `phase8.sh` now require a
non-zero count. `attacker-3` went further: the check reads only a `^## 節` line (`:765`) and the
filled-question range (`:768`), so a guide can pass it with every other `{{...}}` untouched. Each
script now globs the wave's one `study.*.md` — the suffix is `detect_lang(question)`
(`run.py:896-897`) and cannot be recomputed — and fails on any remaining `{{`.

**The run id, resolved twice and wrongly once** (`coldread-0`, `assumption-1`, `assumption-2`,
`attacker-0`, `attacker-1`, `citation-1`). Round 43's resolver preferred today's
`r-<date>-<TARGET>` in **both** modes, so a report run the day after a graded sweep would resolve
an empty directory created that morning and validate the wrong run; and `TARGET` cannot separate
two dated runs sharing a target, which is exactly what the halfway recovery creates. `phase8.sh`
now resolves `--report` by which directory carries `verdict.json`, takes `RUN=<run-id>` as an
outright override, names `RUN` in the failure message, and declares `TARGET` in Phase 8's Consumes
with both Validation commands carrying it. The reasoning is `verdict.md` § "How the sweep script
resolves the run id".

**`report.sh`, three substring weaknesses** (`coldread-2`, `attacker-4`; `coldread-3`,
`attacker-5`; `attacker-6`). `'PASS' in 'not PASS'` is true, `'ok'` sits inside `'broken'`, and
Japanese negates after the verb, so 「達成していない」 contains 達成 — a verdict test that accepted
any of those accepted the opposite verdict. Verdicts are now whole-token matches with an
English negator window before and a Japanese one after, and a line carrying any token of the
opposite verdict is rejected outright. Counts are matched with digit lookarounds, because `19`
satisfied `9`. And each gap must appear as **one entry** — the block around its url's line,
bounded by blank line, bullet, table row or heading, holding its own `site` and `why` and no
other gap's url — because three fields found anywhere in the file passed a table whose reasons
were rotated one row, which sends the owner to the wrong page. Verified against six fixtures:
the negated English verdict, the negated Japanese verdict, the widened counts and the rotated
table all fail; the all-English and all-Japanese faithful reports pass. Reading my own fix for
what makes it answer `true` most cheaply turned up one more: `any` over the lines naming a check
is satisfied by one right line beside one wrong one, so the opposite verdict is now refused on
**every** line carrying the name, and a seventh fixture — the good report with one contradicting
line appended — fails `verdict-contradicted`.

**The `write-study` input set** (`assumption-0`). The plan said three inputs, `wiring.md`'s
mapping reads nine document keys plus two `canon` functions. The plan's sentence was the narrow
one and now names them all, with the reason `master.shipped` can be read there while `master` is
kept off the wave-crossing whitelist: the whitelist governs the boundary, `write-study` reads the
wave it describes.

**The fixture** (`coldread-4`, `coldread-5`), fixed during round 43's own fixes and confirmed
here: a `terminal-url` folding onto another document's `url` is stage **2**, not stage 1; and the
same-claim pair failed all three of stage 3's blocking predicates (different rows, no shared title
token, 18 days apart) so it never reached the stage the fixture exists to exercise. The pair is
now nine days apart, and the blocking graph was re-run to confirm that exactly two pairs reach
stage 3 — the same-claim pair and the CJK pair — which `merge.md` now states as a property of the
fixture rather than leaving to a reader's inference.

After the fixes: `rounds.oversized_phases(plan, 200)` is `[]` (Phase 7 and Phase 8 both went over
and were brought back by moving specification into `verdict.md`, not by rewording); every
`<file>.md § "<heading>"` pointer in the plan and the six companions resolves (23 checked); every
companion `bash -n` is clean and every embedded python heredoc compiles; no placeholder pattern
survives; every fenced JSON block parses.

## Round 45 (2026-09-27) — nine, and the first round the fixes were attacked as code

```
seats-rounds exsource-jev-a41e491b round 45: 9 findings but holes ['outside'] — a hole is not
zero. DO NOT STOP
```

Nine from four seats, down from eighteen, all nine folded, none a repeat of a round-44 item. The
round's character changed: every finding but one is an attack on a **regex or a predicate** written
the round before, read for the cheapest input that satisfies it. That is the loop working as
intended, and it is also why the same-seat zero has not arrived — each round's remedy is new code,
and new code is new surface.

**The recovery that recomputed the date** (`coldread-0`). The resolver deliberately keeps
yesterday's run when today has none; the printed recovery computed its `cp` destination as
`r-$(date +%Y%m%d)-<target>`. A midnight between creating the recovery run and copying the owner's
two files into it therefore named a directory that did not exist. `phase8.sh` gained
`--print-run`, which echoes the resolved directory and exits 0, and the recovery now asks for the
destination instead of computing it — and prints the report command under the derived target too.

**The negation fence, and why it is gone** (`coldread-1`). `didn't PASS` and `cannot PASS` both
read as a positive verdict, and no word list catches a contraction. The window of N characters
before the token was an arbitrary line nothing justified. So the report's **form** became the
contract, stated in Phase 8: the four verdicts go in a two-column table whose second column is
exactly one vocabulary token, prose elsewhere free. `report.sh` cuts the verdict tokens out of the
line and refuses any negation in what remains — which is what lets the FAIL token 未達 be a
verdict while 未 anywhere else is a negation.

**Two number tests** (`coldread-2`; `coldread-3`→`attacker-2`). Digit-only lookarounds accepted
`9.5` and `-9` for an expected `9`; and "label and number somewhere on the same line" let
`graded: 8; reached: 9` satisfy an expected `graded` of 9. Counts now refuse a neighbouring digit,
dot or minus, and each must sit **adjacent to its own label** — at most four characters apart,
none of them a letter, digit, kana or kanji, in either order so a table row and a parenthetical
both work.

**The report under the wrong target** (`attacker-0`, `assumption-0`). The documented report command
carried a fixed `TARGET=jev-proving`, so after a halfway recovery succeeded under its derived
target the report would resolve the failed original run, or find no verdict at all. The Validation
now says the report runs under **the target the sweep ran under**, names the recovery's derived
target as that case, and gives `RUN=<run-id>` as the replacement where two runs share a target.

**The placeholder check that decided nothing** (`attacker-1`) — the round's strongest finding.
Filling every placeholder with an arbitrary constant leaves no `{{` and satisfies `study_present`,
so nothing established that the guide is about this wave. Both scripts now read the guide against
the wave it describes, **importing `gate.study_docs`** rather than reimplementing the word-only
filter: every live, non-`merged-into` document's `key` and the run's own question string must
appear in it. `wiring.md`'s `test_wiring.py` gained mapping assertions on a two-document fixture
for `{{keys}}`, `{{n}}`, `{{sources}}`, `{{proposal}}` and `{{numbers}}`.

**Three placeholders with no stated derivation** (`assumption-1`), and a second error found while
fixing it. `{{question}}`, `{{sources}}`, `{{wave}}` and `{{n}}` are each one expression now. And
the order's source was wrong in both the plan and `wiring.md`: it is each document's `rank`, which
`run.py rank` writes into `new.json` (`run.py:1742-1747`), **not** the run-level `ranking.json`
(`run.py:1748-1779`), which is the shelf's cross-wave ledger and does not live under the wave at
all. My own round-44 fix introduced that one.

**`--precheck` had the grading run's exit contract** (`citation-0`). The plan gave the flag the
write-and-four-check contract while `phase8.sh` calls it before either wave exists, when all four
checks must be false for want of input; and `verdict.md`'s "full CLI" omitted the flag entirely.
It is now documented as a separate mode — reads `owner-picks.json` and the table only, computes no
check, writes no file, exits 0 with `PRECHECK-OK <n>`, 3 with one `STUB-ROW <id> <url>` per
offending pick, 2 on malformed input, and **never 1**, there being no check to fail.

**The hole: `outside`** (`outside#4`). The seat replied with a bare assertion object and no
`findings` key, so nothing landed — its third format failure across three rounds. Its brief was
also stale: it still asked whether x.com accepts a session replayed into a headless Chromium, a
question the owner retired when x became a hand-read source (said#37) and the plan stopped opening
x in any browser. The brief was replaced rather than re-sent: the format instruction now pins the
reply's first five characters, and the question is the one external fact the current plan actually
rests on — whether `@jkudish/jev-browser@0.4.1` exists as a published npm version, given G18's
ruling that the package is used exactly as published with no fork and no patch.

Sweep after the fixes: `rounds.oversized_phases(plan, 200)` is `[]` — Phase 8 went over three
times and came back by folding the run-shape paragraph into its `verdict.md` pointer and cutting a
corpse note duplicated in Rejected alternatives, never by rewording. 23 `§` pointers resolve;
every `checks/*.sh` passes `bash -n`; every heredoc closes and every embedded python compiles;
fixture JSON parses; no placeholder pattern survives. `report.sh` was re-run against eleven
fixtures — two faithful reports (all-English, all-Japanese) pass, and nine adversarial ones fail
with the right reason each: negated English verdict, negated Japanese verdict, contradicted
verdict, contraction, `cannot`, widened count, decimal and negative counts, mispaired labels, and
a gap table with its reasons rotated one row.

## Round 46 (2026-09-28) — twelve, four of them on one line, and a hole that is a runtime

```
seats-rounds exsource-jev-a41e491b round 46: 12 findings but holes ['outside'] — a hole is not
zero. DO NOT STOP
```

Twelve from four seats, all twelve folded. Four of them are the same line — a printed recovery
command I added in round 45 — which is worth naming: the loop is now finding defects in the
previous round's *remedies* faster than in the plan, and every remedy this round is code.

**`<report path>`** (`coldread-0`, `assumption-0`, `attacker-0`, `citation-0`). Angle brackets are
redirection in both shells, and the report path is fixed by Phase 8's Targets, so there was nothing
for an executor to supply. `phase8.sh` declares `REPORT_PATH` once and the recovery prints the
literal path. No angle bracket is left in anything the script prints.

**The table I specified and did not enforce** (`coldread-1`, `attacker-3`, `citation-1`). Round 45
put a two-column verdict table into the plan as the contract, then enforced only "a line containing
the name and a token" — which accepts prose, and accepts a cell reading `PASS OK`: two verdicts and
no decision. `report.sh` now parses rows. Per check it takes the second cell of every row whose
first cell is exactly that name, and fails on no row, more than one row, a cell that is not exactly
one vocabulary token, or the wrong verdict. The negation machinery went with it — a one-token cell
cannot be negated — leaving one prohibition on prose: **a line naming a check may not carry a
verdict token**, because a table saying `PASS` beside a sentence saying it failed would otherwise
pass while the owner reads the sentence.

**Two more boundaries** (`coldread-2`, `coldread-3`). `9e2` and `9items` satisfied an expected `9`;
now no alphanumeric neighbour is allowed on either side. And the gap entry accepted headings and
prose blocks although the plan promised one bullet or one table row; now the url's own line must be
a bullet or a row, a bullet carrying its indented continuation lines.

**A count is not a free suffix** (`attacker-1`). With a base run and a `-r2` run on disk, the count
is 2 and names the occupied `-r2`. The block scans for the first unused suffix, capped at 99, and
the residual race is **stated rather than engineered away**: `run.py new` already refuses loudly, so
the printed block says a `RUN-EXISTS` means another session took the suffix and re-running picks
the next.

**「restated against」 was a judgement dressed as a rule** (`assumption-1`). `{{q1}}` now has a
format string, and so do `{{criteria}}`, `{{disposition}}` and `{{off_axis}}`, which had the same
defect.

**The finding that turned up a worse error of mine** (`attacker-2`). The seat said the guide check
proves too little. Reading `write_study` in full to answer it showed something worse: `run.py`'s own
`write_study` substitutes `{{wave}}`, `{{n}}`, `{{question}}`, `{{sources}}`, `{{sns_items}}` and
the per-cluster `{{project}}`, `{{count}}`, `{{grades}}` and `{{keys}}` (`run.py:901-944`, read
2026-09-28). So round 45's assertion on the keys and the question tested `run.py rank`, not
`runhelp.py write-study` — and `wiring.md` had been attributing nine of `run.py`'s own substitutions
to `write-study` since it was written. `wiring.md` is rewritten around the true division:
`write-study` fills the **seven** the template still carries. Both scripts now assert three of the
seven **against the wave they describe** — every `数字` fragment must be a substring of some live
document's `claim`, every `何を出したか` entry must appear in some `master.shipped`, and every
`planner 案` must be exactly one of 採る/落とす/保留 — plus no remaining `{{`, a non-empty `Q1`, and
`rank`'s own keys still present. Six adversarial guide fixtures fail with the right reason:
arbitrary constants, a qualified proposal, an empty `Q1`, a surviving placeholder, dropped keys, an
invented `shipped` url.

**The hole, and why it is now a substitution** (`outside#4`). Third round, third reply with no
`findings` key — this time the content was right (`github.com/jkudish/jev-browser` releases,
`expect_contains: "@jkudish/jev-browser"`) and only the envelope was missing. Three rewrites of the
format instruction, each blunter than the last, have not fixed it, and the reason is the runtime:
the ChatGPT desktop app returns free-form text, so nothing constrains its shape. `grok` takes
`--json-schema` and its schema-constrained object arrives under `structuredOutput` (seats
`reference/grok-json.md`), so the envelope stops being something the seat has to remember. Round 47
runs the seat with `--substitute-runtime chatgpt=grok`, which the owner permitted for this audit
(「grokを使ってOK」), and the round is recorded as a fallback run. The question is unchanged: whether
`@jkudish/jev-browser@0.4.1` exists as a published npm version, which is what G18 rests on.

Sweep: `rounds.oversized_phases(plan, 200)` is `[]` — Phase 7 and Phase 8 each went over and came
back, Phase 7 by folding the placeholder list into `wiring.md` and Phase 8 by one real line
deletion. Every `checks/*.sh` passes `bash -n`, every heredoc closes and every embedded python
compiles, and the new guide block was executed against a synthetic wave: one faithful guide passes,
six adversarial ones fail.

### Round 47 — 13 findings, all folded (2026-09-28)

```
seats-rounds exsource-jev-a41e491b round 47: 13 findings (coldread=4, assumption=2, attacker=4,
citation=2, outside=1), 13 folded
```

Four seats resumed, `outside` dispatched cold on `grok` (`--substitute-runtime chatgpt=grok`,
permitted by the owner for this audit) — a fallback run, and the run in which that seat's
three-round hole closed. Count line 18 → 9 → 12 → 13 across rounds 44–47: not converging, and the
reason is structural rather than accidental — three of these four seats found their defect in the
*previous round's remedy*, so each fix is new surface.

**Three seats on one printed recipe** (`coldread-0`, `attacker-1`, `attacker-2`). The
`VERDICT-HALFWAY` branch printed a four-command recovery with `TARGET=<derived>` baked into it, and
the three attacks compose into one verdict: re-running that printed command keeps the baked target
and never re-derives a suffix, so the "if it dies RUN-EXISTS, run it again" instruction is false; at
`-r99` the loop stops on an occupied suffix and leaves no executable alternative at all; and if
another session creates the selected run first, `run.py new` is never reached, no `RUN-EXISTS`
occurs, and matching question metadata makes the script **adopt the stranger's run** and copy the
owner's hand-written files into it. A recipe cannot be made correct, so it stopped being a recipe:
`phase8.sh --recover` is a mode the script **executes**. It advances `n=2..99` itself, skipping a
suffix any dated run sits under and advancing only on `RUN-EXISTS`; it copies the owner's two files
into the directory **this process created**, found by the glob that was empty one line earlier and
required to match exactly one; and exhaustion is `RECOVER-EXHAUSTED` with a runnable alternative
under a fresh suffix base. It hands over with `exec env -u RUN`, because the `RUN=` it is given
names the halfway run. Exercised against a stub `run.py` over nine cases: the happy path, an older
dated run under `-r2`, a `RUN-EXISTS` race, a non-`RUN-EXISTS` failure from `new`, all 98 suffixes
taken, the printed alternative, a missing owner file, a non-halfway run, and a missing `Q`.

**The seven that were ten** (`assumption-0`, `citation-0`, and the third correction of this one
sentence in three rounds). Re-measured on 2026-09-28: `templates/study.md` carries 18 placeholder
names, `run.py`'s own `write_study` substitutes nine of them, and `{{disposition}}` is in no
template at all — `run.py` **writes** it into each SNS line as a literal (`:930-932`) and leaves it
standing. So `write-study` fills **ten**: `{{criteria}}`, `{{shipped}}`, `{{numbers}}`,
`{{proposal}}`, `{{disposition}}`, `{{off_axis}}` and `{{q1}}`–`{{q4}}`, of which `q2`–`q4` are
written empty. Corrected in the plan, in `wiring.md`, and in both check scripts' comments. Round
46's audit entry above says "seven"; it is wrong and this entry supersedes it.

**Two rules that overlapped and one that was inverted** (`coldread-2`, `coldread-3`). `{{proposal}}`
listed three conditions as if they were disjoint, but a grade-B group carrying an `unclear` merge
row satisfies two of them; it is now an explicit precedence, 保留 first, because a recommendation
made over a doubtful identity is the one that has to be withdrawn. `{{disposition}}` had the
SKILL sentence 「落とすのは link だけの転載に限る」 backwards — keeping only a digit-bearing or
grade-A/B claim drops a substantive non-numeric grade-C post, and 限る names an exception, not a
threshold. 残す is now the default and 落とす the narrow case: an empty `claim`, or a `claim` that is
a substring of its own `title`. `test_wiring.py` asserts both, including the both-at-once fixture.

**And one of mine** (`attacker-0`). A `replace_block` of 12 lines with 9 had deleted Phase 7's
`- Produces:` heading outright, leaving its bullets hanging under Consumes. Restored. The lesson is
mechanical: assert on the **last** line of a slice, not only the first.

**The hole closed** (`outside-0`, held). `https://registry.npmjs.org/@jkudish/jev-browser` lists
0.4.1 as published (`2026-09-20T20:15:32.453Z`, tarball `jev-browser-0.4.1.tgz`) — so G18's pin
names a real version — and its `latest` dist-tag is **0.8.0**. That second half is the finding: G18
now says it, because an executor who installs `latest` silently invalidates every `dist/*.js` line
number this plan cites.

Also folded: `report.sh`'s `_entry` now returns the bullet that **encloses** a matched line (a gap
spread over a bullet's continuation lines used to fail, and a line in no bullet used to pass);
ASCII count labels are matched with non-alphanumeric boundaries, so a substring label cannot satisfy
adjacency; the prose scan exempts only the genuine verdict row, so a decoy row no longer licenses a
sentence contradicting it; and Phase 7's Consumes now declares **Live** as `gate.study_docs`
(`gate.py:679-683`) dropping `seen-in-shelf-word-only` docs (`gate.py:674-676`).

Sweep: `rounds.oversized_phases(plan, 200)` is `[]`. Phase 7 went over and came back by moving the
jev-row stubbing command out to `checks/stub-jev-rows.py`; Phase 8 went over twice and came back by
moving the report contract to `verdict.md` § "What the report must satisfy" — two reworded
"compressions" in between netted exactly 0 lines, which is now the fifth time that has happened.
Every `checks/*.sh` passes `bash -n`, all ten embedded python blocks compile and both embedded JSON
blocks parse, all 25 `<file>.md § "<section>"` pointers resolve to a real heading, no fenced JSON
fails, no plan placeholder pattern appears, and no absolute home path is written anywhere.
`report.sh`'s 19 fixtures still behave: `good`, `jgood` and `multiline` print `REPORT-OK`, the other
sixteen fail with the right reason each.

### Round 48 — 9 findings, all folded; the `outside` seat is a hole again (2026-09-28/29)

```
seats-rounds exsource-jev-a41e491b round 48: 9 findings but holes ['outside'] — a hole is not zero
```

All five seats resumed for the first time, `outside` included — and it returned no findings for a
new reason: `exit 1: You've reached your free Grok Build usage limit for now`. Not an envelope
failure, not a stale brief: the runtime's balance. Recorded as a hole per grill-plan's rule that a
dead runtime is a hole and not a clean answer, and the round is a fallback run.

**Three measurements against `run.py` that the plan had guessed at** (`coldread-0`, `coldread-1`,
`coldread-3`). `templates/study.md:28` is already `Q1: {{q1}}`, so `wiring.md`'s format string —
which began `Q1: …` — renders `Q1: Q1: …`, and the guide check's non-empty test passes it; the
prefix is gone and both check scripts now fail on a doubled label. `study_project_id`
(`run.py:825-829`) groups by `canon.project_key(same-project)` when that field is a non-empty
string and by `canon.project_key(key)` otherwise, so **`key` and `same-project` are inputs of
`write-study`** and "grouped by `canon.project_key`" was the rule for only the documents that name
no project. And `cluster_study_projects` gives **every** document a group id, falling back to its
own key (`run.py:842`), so `{{off_axis}}` could never hold a document: the placeholder is now
documented as the empty string every time, with the citation, instead of describing an unreachable
branch. Cluster membership itself was already pinned — edit 7 builds `ranked_docs` from `live` and
`write_study` is called with it (`run.py:1780`, `:1791`) — and `wiring.md` now says so.

**A rule with no rule in it** (`coldread-2`). "The digit-bearing fragments of each member's
`claim`" left the executor to invent whether a fragment is a number, a token, a clause or a
sentence, all of which satisfy the substring check. It is now mechanical: split the `claim` on
`、`, `。` and newlines, strip each piece, keep the pieces holding a character in `[0-9０-９]`,
`、`-join them in `rank` order. Nothing is reformatted and no piece is split further, so every
fragment is a substring of its own document's `claim` by construction.

**The boundary fix that was only half a fix** (`attacker-1`). Round 47 gave the ASCII count labels
whole-token boundaries and left the Japanese ones bare, on the reasoning that CJK has no word
boundaries — and 到達 sits inside 未到達, so a report stating 「未到達: 8」 satisfied an expected
`reached` of 8 and could print `REPORT-OK` while reporting the opposite quantity. A Japanese label
now carries an asymmetric boundary: no kana or kanji may precede it, no kanji may follow. The
label-number gap in exchange accepts up to four kana, because 「母数は 9 件」 and 「到達した 8 件」
are how the count is actually written — and four is what keeps 「到達していない 8 件」 out, していない
being five kana. What the rule still cannot read is a short kana negation (「到達せず 8 件」), which
`verdict.md` now states rather than implies.

**A mutation with no guard** (`attacker-2`). The recovery copy runs before `set -e` is in force,
so a failed or partial `cp` continued into `RECOVER-INTO` and started the sweep. It is now guarded
twice: on `cp`'s own status, and by a block that re-reads both files at the destination and
compares them to the halfway run's. Exercised with an unwritable destination and with a truncated
source; both stop before the sweep starts.

**And the recovery command's own target** (`citation-0`). `TARGET=x bash $0` is an assignment for
that command only, so `$TARGET` is not in the printed line's environment: recovering a run made
under a non-default or already-derived target silently started a `jev-proving-r<n>` lineage. The
printed command now carries `TARGET` as well as `RUN`, verified under a derived target — the print
names `jev-proving-r2-r<n>`.

Also folded: `assumption-0` — Phase 8's Consumes claimed both `TARGET` and `RUN` are carried by
every Validation command, when `RUN` is an override neither carries and on a first sweep there is
no id to name yet; and `attacker-0` — the claimed `test_wiring.py` mapping test never asserted
`{{criteria}}` and tested `{{off_axis}}` only where its emptiness was an accident of the fixture,
so it now covers `criteria` against the fixture's own question, `off_axis` on two separately
clustering documents, the no-`Q1: `-prefix rule, and cluster membership in both directions.

**Three things this round made durable rather than temporary.** The session's scratchpad was wiped
between rounds, taking the 19 report fixtures and the sweep script with it, and the round-47 entry
above cites both as evidence. They now live in the repo, and the sweep runs them:
`checks/report-fixtures/run.py` (25 reports, 3 that must pass and 22 that must fail with a named
reason) prints `FIXTURES-OK 25`; `checks/study-fixtures/run.py` (9 guides) extracts the `STUDY`
heredoc from **both** phase scripts, asserts the two copies are identical except for their `TAG`
line, and prints `STUDY-FIXTURES-OK 9`; and `checks/sweep.py` is the nine-group consistency sweep
this trail has been describing in prose since round 39, ending in `SWEEP-OK`.

Sweep: `SWEEP-OK` — no phase over 200 lines, every `checks/*.sh` passes `bash -n`, 16 embedded
python blocks compile and 2 embedded JSON blocks parse, 25 `§` pointers resolve, no fence
imbalance, no placeholder pattern, no absolute home path, and both fixture suites green.

### Round 49 — 6 findings, 5 folded and 1 refuted; `assumption` returns its first zero (2026-09-29)

```
seats-rounds exsource-jev-a41e491b round 49: 6 findings (coldread=1, assumption=0, attacker=3,
citation=1, outside=1), 5 folded
```

A fallback run: grok's free balance is still exhausted (probed directly, 2026-09-29), so the
`outside` seat was substituted onto **codex** — the same vendor as the other four, which costs the
panel its off-vendor contrast. The trade was taken because that seat's answer is a `url_resolves`
assertion **`verify.py` fetches and judges itself**, so the runtime supplies the candidate page and
not the verdict. `assumption` returned **zero findings** — the first same-seat zero of the audit.
Counts: 13 → 9 → **6**.

**The suites nothing ran** (`coldread-0`, `attacker-2`, one defect found twice). Round 48 moved the
fixture suites into the repo and `wiring.md` claimed they guard the guide assertions — but no
Validation command invoked either one, so "the claimed nine-fixture guard and cross-script
identity check are unreachable". The remedy is to make the claim true: `checks/phase7.sh` and
`checks/phase8.sh` now both run `study-fixtures/run.py` immediately before `runhelp.py
write-study`, and the report stage of `phase8.sh` runs `report-fixtures/run.py` before it hands
the real report to `report.sh`. Each stops its phase with a named message.

**A fixture instruction that could fail a correct implementation** (`attacker-0`). The round-48
mapping test said two documents with "distinct `key`s and no `same-project`" must yield two
clusters — but `canon.project_key` reduces `gh:owner/repo/a` and `gh:owner/repo/b` to the same
`gh:owner/repo` (`canon.py:275-290`), so two documents from one repository cluster together
however their keys differ. The instruction now requires distinct `canon.project_key(key)` values.

**The negation class, closed rather than patched** (`attacker-1`). Round 48 let the label-number
gap hold up to four kana so 「母数は 9 件」 would read, and observed that していない is five kana —
but 「到達せず 8 件」 is two and 「到達なし: 8」 is three, and both state the opposite quantity.
No mechanical rule can read a negation, so the gap now admits **punctuation and whitespace only**:
「到達: 8」 or 「8(到達)」, and 「母数は 9 件」 must be written 「母数: 9 件」, which `verdict.md`
states. `jparticle` flipped from must-pass to must-fail on all four labels, `jnegzu` and `jnashi`
joined it, and the suite is `FIXTURES-OK 27` (3 pass, 24 must fail).

**Refuted** (`citation-0`). The seat said `phase8.sh:224` still prints the recovery command without
`TARGET`. The file says otherwise: line 250 is `echo "    Q=… TARGET=$TARGET RUN=$RUN bash $0
--recover"`, and the fix was round 48's fold of this seat's own previous finding. Verified by
running the script against a halfway run under a derived target — the print names
`jev-proving-r2-r<n>`. The seat was reading the line number it recorded before that fold.

**Held** (`outside-0`). `https://registry.npmjs.org/jevctl` contains `0.2.3` and its `latest`
dist-tag **is** 0.2.3, so unlike `@jkudish/jev-browser` — pinned at 0.4.1 while `latest` is 0.8.0 —
the `jevctl` pin carries no drift risk today. G18 now records that asymmetry in one clause.

Note on the verifier: five of the six `text_at` assertions came back `malformed:text_multiline`
(the verifier takes one line, the seats quoted four to eight) and one `unverifiable:out_of_scope`
(a `.sh` under `_dev/`). None of that makes a finding wrong — it means these six were judged by
hand against the primary sources, which is what the notes above record.

Sweep: `SWEEP-OK`, with both suites green inside it.

### Round 50 — 1 finding, folded; four of five seats return zero (2026-09-29)

```
seats-rounds exsource-jev-a41e491b round 50: 1 findings (coldread=1, assumption=0, attacker=0,
citation=0, outside=0), 1 folded
```

A fallback run again (`outside` on codex, grok's balance still exhausted), with no holes.
`assumption`, `attacker`, `citation` and `outside` all returned **zero**; only `coldread` found
anything. Counts: 9 → 6 → **1**.

**The one finding** (`coldread-0`). Round 49 wired the fixture suites into both phase scripts, and
all three failure messages said "run `study-fixtures/run.py`" or "run `report-fixtures/run.py`" —
a relative, non-executable path that does not exist from the arbitrary working directory both
scripts are documented to support, so an executor who hit the failure still had to guess the real
command. Each message now prints it on its own line: `python3 $HERE/study-fixtures/run.py`, with
`$HERE` from `cd "$(dirname "$0")" && pwd`, verified absolute when the script is invoked by a
relative path from a different directory.

Sweep: `SWEEP-OK`, both suites green.

### Round 51 — 0 findings from all five seats; the audit closes (2026-09-29)

```
seats-rounds exsource-jev-a41e491b round 51: 0 findings from all 5 seats (coldread=0,
assumption=carried, attacker=carried, citation=carried, outside=carried) — converged
```

`rounds.py count` exits 0 and `holes` is `[]`. This is the same-seat zero the skill's convergence
line asks for: the seats that opened the loop worked until their doubts ran out.

**What `carried` means here, exactly.** Round 50's only remedy touched the two phase scripts
(`checks/phase7.sh:146`, `checks/phase8.sh:201`, `:307` — the three fixture-failure messages), not
`exsource-jev.md`. `rounds.py` diffs the plan file against the previous round's
`plan.snapshot.md`, found it byte-identical, and carried the four seats that had landed `ok` with
zero on those exact bytes (`rounds.py:484-524`; the docstring states the reason — a resumed seat
sent an empty diff answers in one turn, which a tooled runtime's guard reports as a hole, so a
round over an unchanged plan converts clean zeros into holes and the loop cannot close). Only
`coldread` was dispatched, because it was the seat that raised the finding and its disposition is
new information. It returned zero.

So the honest statement of what this zero covers: five seats' zeros over the plan text, and
`coldread`'s zero over the corrected companion scripts as well. The three changed lines were
failure-message text inside the scripts; the seat that reads the plan as an executor running its
commands is the one that saw them.

**Runtime, recorded as a fallback run once more.** `outside` ran on codex, not grok: grok's free
balance is exhausted (`You've reached your free Grok Build usage limit`, probed directly
2026-09-29), so `--substitute-runtime chatgpt=codex` carried that seat. The panel therefore has no
off-vendor seat, which is the audit's one standing weakness. It was taken because that seat's
output is a `url_resolves` assertion `verify.py` fetches and judges itself, so the seat's runtime
does not decide whether its finding holds.

**The shape of the convergence.** Counts across the last eight rounds: 18 → 9 → 12 → 13 → 9 → 6 →
1 → 0. Two changes produced it. First, claims became *executed* checks rather than described ones:
`--recover` is a mode of `checks/phase8.sh` rather than a printed recipe, and the two fixture
suites (`report-fixtures/`, 27 reports, 3 pass / 24 fail; `study-fixtures/`, 9 guides, 1 pass /
8 fail) are invoked by the phase scripts, so a future remedy that loosens a check fails the phase.
Second, the audit's own evidence was moved into the repo after the scratchpad wipe, so an entry
citing a fixture can be re-run by anyone reading this file.

Final state of the draft at the closing zero: `exsource-jev.md` 2091 lines, `oversized_phases` →
`[]`, `checks/sweep.py` → `SWEEP-OK` with both suites green.

**Not accepted yet.** Convergence is the audit's end, not the owner's. The plan and this trail go
to the owner; execution is outside this stage.

### Rounds 52-55 — the four rounds that audited the audit's own repairs (2026-09-29)

```
round 52: 5 findings (coldread=1, assumption=1, attacker=2, citation=1, outside=0), 5 folded
round 53: 5 findings (coldread=1, assumption=1, attacker=1, citation=1, outside=1), 5 folded
round 54: 5 findings (coldread=1, assumption=1, attacker=2, citation=1, outside=0), 5 folded
round 55: 9 findings (coldread=2, assumption=2, attacker=2, citation=2, outside=1), 9 folded
```

These four rounds exist because of an edit made **after** round 51's zero, by the planner and not by
a seat: Phase 8 had no `**Acceptance**` block, which the skill requires of every phase and which
five seats had not caught in 51 rounds. Adding it re-opened the loop, and what followed is worth
recording in full, because it is the loop's own failure mode rather than the plan's.

Of the findings in these four rounds, **4/5, 5/5, 5/5 and 9/9** stood on text the round before had
added. Each round found real defects — none of the twenty-four was refuted — and each round's
defects were in the previous round's remedy:

- **52** — the Acceptance sentence routed every failed check to "escalation 1 or 2", but escalation
  1 is check (4) alone and escalation 2 is not a check at all (it fires on `--precheck`, before the
  sweep). Checks (1) and (3) had their own bullets; **check (2) had no branch anywhere in the
  phase**. Separately, `attacker` found that `phase8.sh` asserted three of the four checks and never
  `four_picks['pass']`, so an inconsistent `verdict.json` printed `VERDICT-OK` while a faithful
  report stated that fourth verdict FAIL and printed `REPORT-OK`.
- **53** — the check-(2) bullet written in 52 assumed `main_unread` always names a path main opened;
  it has three clauses (`wiring.md:506`). It also sent the executor to `--recover`, which was
  documented for a run that died mid-sweep.
- **54** — the replacement prose invented a fresh-`TARGET` path with no derivation rule, no command
  and no step carrying the owner's two files, so the fresh run would stop at `VERDICT-PENDING`.
  `citation` found the defect worth the whole stretch: `phase8.sh` sets `set -e` (`:212`) and runs
  `gate.py all` (`:398`) before `verdict.py` (`:399`), so a gate BLOCK ends the run with **no
  `verdict.json`** — while the plan claimed the offending binary was recorded in it. The remedy
  went back to the mechanism that already existed: `--recover`'s guard asks only that
  `waves/00/new.json` exist, which a finished run also satisfies, so only its wording was
  halfway-only.
- **55** — five seats on one defect: the plan's prose carried `bash $0 --recover`, and `$0` in the
  executor's shell is the shell, not `phase8.sh`. Four more on "the two JSON files", a pronoun with
  no antecedent in a paragraph that had just said `verdict.json` does not exist — and `coldread`
  went further: `--recover` copies only the owner's two files and starts a fresh sweep, so the
  second terminal action that 54 invented (main rewrites its own text) is discarded by the recovery
  it points at. That action was removed rather than repaired.

The remedy for 55 is the shape that has ended every previous cycle in this audit: it moved work out
of prose and into something that executes. `phase8.sh` now wraps `gate.py all` so a BLOCK prints
`VERDICT-GATE-BLOCK` and the runnable recovery line with `Q`, `GENRE`, `SINCE`, `TARGET` and `RUN`
filled in — from inside the script, where `$0` resolves and the four values are in hand. The plan
carries no command for this case at all; it points at that output.

**Why the loop stops here, and it is not a zero.** The owner asked mid-round whether the loop was
still paying for itself. Measured over 55 rounds: 631 findings, 613 folded, 6 refuted, 12 owner;
4.9M characters of briefs; and, of the 466 findings that quoted the plan, half stood on text a
previous remedy had added. The owner's decision was one confirming round and then a stop regardless
of its count (`d-ah-20260929-215049`). Round 55 was that round, its nine findings are folded, and
the loop is closed by that decision rather than by a zero. What that means for a reader of this
plan, stated plainly: **the seats' last unanimous zero was round 51, on a draft without Phase 8's
Acceptance block; everything after it is planner-side repair confirmed by four rounds of seats but
never by a clean round.** Across the four rounds the plan went from 2,091 lines to 2,095: an
Acceptance block added and six structural cuts inside Phase 8 to pay for it, the phase itself
sitting at exactly the 200-line cap throughout.

---

# The second loop (2026-09-29 to 2026-09-30)

## Why it reopened

The first loop closed on an owner decision with the seats' last unanimous zero four rounds
behind it. What reopened the audit was not that residue but the frame: four live questions
went back to grill -- whether exsource's premise is "a search for primary sources" (q79),
the 24 candidate rows (q78), where the API line falls (q77), and the wording of pass
criterion (3) (q76) -- and the answers changed the outcome slot. The grill session bred
questions q171 to q190 out of them; all are resolved or dropped, and `slots.py q list
--live` prints no row.

What the revision changed, in the owner's own decisions:

- **SNS leaves the agent's field entirely.** `community-x`, `community-reddit`,
  `chinese-zhihu`, `chinese-wechat-mp` and two chase partners move to `status: stub`
  (q172, q173). Another row that meets an SNS URL while browsing does not open it and does
  not record it as a chase target (q174). The owner's word: 「sns系はagent側から全く提案する
  必要がない、考える必要がないという前提でOK. x, reddit, zhifu, weibo, wechatなどなど.」
- **The `pointer-only` inversion narrows to three article sites** -- `chinese-csdn`,
  `chinese-juejin`, `chinese-segmentfault` -- and not the six the first loop had settled on,
  because three of the six were the SNS rows (q176).
- **The owner's hand-off before a run disappears.** The good-page list moves after the run
  and becomes the coverage complaint (q172), so nothing is handed to a worker.
- **The API line is redrawn as declared-or-not.** `web-general` declares one keyless search
  endpoint on its route and fetches it through Phase 1's `fetch_declared`; the prohibition's
  predicate is a request needing a key, a token, a contract or a login state, and a keyless
  search endpoint does not meet it (q181, q185, q186). This one answer refuted three seat
  findings later in the loop.
- **The plan carries no improvement cycle.** Rewriting a row in answer to a complaint is
  outside the work; what the plan owes is the trace that makes a later diagnosis possible --
  which stage each missed item fell at (no row covers it / a row covers it but returned
  nothing / a filter dropped it) (q190, q187-189 dropped).

The draft was rewritten against that frame and the loop restarted at round 1.

## The instrument

Four repository seats -- `coldread` (coverage), `assumption` (interfaces), `attacker`
(validations), `citation` (quoted sources) -- on runtime **codex**, which is the change from
the first loop's grok. `outside` joined at round 10 on runtime `chatgpt` through the owner's
signed-in desktop app, effort pinned at 極高, `resolved_model` recording
`chatgpt:最新/max`. `SEATS_DEFAULT_RUNTIME=codex`; every round printed its runtime line
before a worker started.

## The count

33 rounds, 307 findings.

| disposition | n | share |
| --- | --- | --- |
| folded | 293 | 95.4% |
| refuted | 11 | 3.6% |
| declined | 3 | 1.0% |
| owner | 0 | -- |

By seat:

| seat | findings | folded | refuted | declined |
| --- | --- | --- | --- | --- |
| attacker | 107 | 102 | 2 | 3 |
| assumption | 82 | 81 | 1 | 0 |
| coldread | 66 | 61 | 5 | 0 |
| citation | 44 | 44 | 0 | 0 |
| outside | 8 | 5 | 3 | 0 |

Two rates are worth naming. **`citation` was never wrong**: 44 findings, 44 folded, not one
refuted -- the seat that only checks whether a quoted line says what the plan claims has
nothing to be wrong about, and every time it spoke the plan had drifted. **`outside` was
wrong most often**: 3 of 8, the highest rate on the panel, which is the shape its own
contract predicts -- its rows are `url_resolves` assertions that `verify.py` fetches and
judges, so a refuted there means the page did not say what the seat claimed.

## The shape of the curve

| rounds | findings | what they were |
| --- | --- | --- |
| 1-4 | 133 | the first read of a freshly reframed draft |
| 5-9 | 62 | the interfaces between phases, and the checks that answered true too cheaply |
| 10-15 | 24 | `outside` joins; the tail of the first pass |
| 16-18 | **0, 0, 0** | three consecutive zeros -- the loop's first convergence in this chain |
| 19 | 17 | the ADR extraction reopened it (below) |
| 20-32 | 71 | the worker deadline, the budget, and the `jevjudge` surface it exposed |
| 33 | **0** | every resumed repository seat returned nothing |

**Rounds 16 to 18 were a real convergence and it did not hold.** The owner then read the
plan and asked why it had grown so thick -- 「そもそもなんでこんなに厚くなってるんだ？余分な
文章を入れていないか.」 -- and, after being shown that the weight was decision prose,
「これ行数多いのadrだからやん」, then 「A」: extract it into the decisions ledger, every
phase, now. Fifteen units landed (`8bdf1b54`) and the plan came back at 1667 lines
(`b5a581d6`). Round 19 was the first round over that draft and returned 17 findings. That
is the honest reading of the extraction: it removed weight the seats had already cleared and
created 17 new edges where a sentence now pointed at a unit instead of carrying its own
argument.

**Rounds 20 to 32 were one subject.** The owner chose 「A. ワーカー自身に期限を持たせる」 --
the worker holds its own deadline rather than trusting its caller -- and threading that one
value through the plan exposed, in order: that no phase declared the `jevjudge` functions
`worker.md` was calling; that the budget reached only the browser and not every blocking
call; that `grade` was code where it had to be a typed call; that fence 3's suspension under
`--no-filters` was optional where it could not be; that `grade` received no page content;
and that `dispatch.py` holds no run id at all. Each of those was found by a seat reading the
*previous* round's remedy. The last of them, at round 32, is the one to read if only one is
read: `grade(ceiling, raise_, primacy, log_dir, budget)` returned one letter for every body
a row ever fetched, because the ceiling is a maximum and not a grade.

## The eleven refuted, in full

A refuted finding is one where the seat asserted something false about a primary source.
Each is named by its ledger id; the full text and disposition note are in
`rounds.json`.

**Three that one owner answer killed at once** -- `r3-coldread-0`, `r3-attacker-2` and
`r23-outside-0`, all arguing that `https://html.duckduckgo.com/html/` is an HTML search page
and not a declared public API, so fetching it with `curl` breaks the browser-only rule. The
frame draws the line at declared-or-not and then lets jev read whatever body returns; arXiv
answers Atom XML, the Hub answers JSON, DDG answers HTML, and all three are the declared
endpoint's own response (q181). `r23-outside-0` went further and was refuted on a second
ground as well: it reasoned from ordinals 25 and 30 of its own briefing material, which is
finding history rather than the current draft -- `web-general` had lost its
`api-endpoints` declaration two rounds earlier, so the plan emits no curl to that host at
all.

**Three on criterion (2), the same argument three times** -- `r5-coldread-0`,
`r5-assumption-0` and, in its declined form, `r4-attacker-4`: nothing stops main opening a
material path it read out of `new.json`, so the plan cannot mechanically confirm main never
read a body. The frame does not ask for what they demand. `done_criteria` puts criteria (1)
to (3) in one sentence -- 「ここまではrunのlogだけで機械的に決まる」 -- and states that
instrument's limit in the owner's own words under criterion (3): 「logを取らない通信までは
証明しない(logを読む検査の既知の限界)」. Criterion (2) is decided by the same instrument and
inherits the same limit.

**`r1-coldread-1`** -- persisting the secondary page contradicts the premise that only the
reached primary survives. The owner settled it after the finding was raised, said#69:
「解説記事のurlは残してもまあいいか」. The secondary page survives as `found-via` inside the
primary's row, never as an adopted row of its own.

**`r3-attacker-9`** -- handing an owner-list URL back to a worker after the run contradicts
the out-of-scope rule. It does not: `out_of_scope` forbids building a mechanism that
**hides** the list from workers, and says so because the list does not exist during the run.
A post-freeze acquisition reaches nothing frozen -- `new.json` is never rewritten, the
restored document goes to `restored.json`, and the second gate run covers the calls the
restoration made.

**`r5-coldread-1`** -- the premise was simply false. The seat said the report contract reads
a top-level `verdict.json["pass"]` that the preservation rule would leave stale. There is no
such key: `report.sh:70` names four checks, `:74` reads `v[c]["pass"]` -- one nested boolean
per check -- and `:154` reads `v["four_picks"]`. Three of the four names are `gate.py`'s and
are recomputed by the second run; the fourth is `verdict.py`'s and is exactly what the
preservation rule protects.

**`r6-coldread-0`** -- a failed re-acquisition lets the run pass while silently weakening
the owner-override rule. It is not silent: the reconciliation block names each restored URL
and whether acquisition succeeded, and a report fixture holds the failed case. It does not
fail the criterion because `unassigned` stays empty and because the owner's sentence
overrides the *filters*, not the outcome slot's primary-only premise -- an unread page has no
asserted primacy. Failing on it would make the pass depend on a third party's uptime.

**`r24-outside-0`** and **`r28-outside-0`** -- both were already folded. The first raised
curl's proxy environment variables, which this same seat had raised at round 20 and which
the plan answers in four places (`--noproxy` with a single asterisk in the fixed argv, the
`man curl` ENVIRONMENT quote beside it, the Phase 8 predicate requiring rather than
permitting that token, and a must-fail fixture with it removed). The second raised arXiv's
one-request-every-three-seconds terms, which Phase 1 carries as a cited floor held under
`flock` across the wait and the subprocess. Both are the cost of a seat whose runtime cannot
resume: `outside` is dispatched cold every round and re-derives what it already found.

## The three declined, for the owner to read

Every one of these is **true**. Each was declined because the only remaining fix is a guard
against this plan's own executor or its owner, which the skill says to decline outright, and
each carries the two conditions that reopen it.

The line numbers in `rounds.json` are where each finding was *raised*; the plan has moved
since, so the locations below were re-derived against the current draft on 2026-09-30 and
each is quoted, not just numbered.

**`r2-attacker-12`** -- an owner list authored before the results were frozen but left
untracked until a later commit passes the ordering test, so commit order does not establish
authoring order. Now at **plan:1666-1668**, the three-line `git merge-base --is-ancestor`
block. *Accepted risk*: the check establishes commit order, and the plan states the residue
in its own sentence -- "Whether the owner read the results before writing is **not** checked"
(plan:1673, citing **d-ah-20260930-154335**, which also records why mtime and an embedded
sha were both rejected) -- rather than implying more. *Reopens if*: the owner asks for a
contest criterion, or a run shows a list that actually predated the freeze.

**`r4-attacker-4`** -- nothing enforces that main's declared inputs are its only inputs, so
main could open a material path it read out of `new.json` and still pass criterion (2). Now
at **plan:1344**, where the surface has grown from the two files the finding named to three
-- `new.json`, `verdict.json` and `table-gaps.json`. *Accepted risk*: the path is in
`new.json` by the owner's own word, so the only fix left is sandboxing the main session's
file reads. What was done instead is visible in the current text: `two_main_unread` asserts
three clauses, and (a) no document carries a body key and (b) no material file is referenced
other than as an opaque path string **hold whatever any process did**, while (c) the
`main-reads.jsonl` clause only corroborates. The residue is what (c) alone would have
claimed. *Reopens if*: the owner asks for a sandboxed main, or the material path leaves
`new.json`.

**`r10-attacker-1`** -- the curl gate fails `curl -q --url=https://export.arxiv.org/api/query`
(now at **plan:1577**),
whose URL is unambiguous and matches a declaration, so the gate is stricter than the frame's
URL-only criterion read on its own. *Accepted risk*: taken rather than carved around, because
the fix is an exception list for option forms judged unambiguous and that list is the
blacklist the clause already rejected for never terminating. What changed instead was the
*reason*: argv must be complete (`-q`, or curl may have read `.curlrc`) and must be the
destination (no `--request-target`, `--resolve`, `-x`), and only then does the frame's test
mean anything. This plan emits no curl outside `fetch_declared`, so no legitimate line is
refused. *Reopens if*: a phase needs curl outside `fetch_declared`, or the frame is revised
to name invocation style.

## `outside`, measured

Dispatched 17 times across the loop; **11 landed, 6 died on a timeout** (rounds 17, 19, 26,
29, 30, 33). Five of the six carry `exit 5: TIMEOUT after 900s` with `payload: null` -- zero
bytes of output, not a truncated answer -- and round 17's is the subprocess-level
`TimeoutExpired` of the same wait. The constant is `chatgpt.py:47 TIMEOUT = 900`.

It has not been changed, and the recommendation on record is not to change it: a dispatch
that returns nothing after 900 seconds when the successful ones return in a small fraction of
that is a stall, not a budget shortfall, and a larger number buys a longer wait for the same
nothing. The remedy used every time was to re-dispatch, and it landed on the retry each
time. Recording the distribution beside the constant, or lowering it to 400, was offered to
the owner and is **not** authorised.

## What this loop has not proved

- **The plan has never been read by a cold seat in its current form.** Round 33's zero came
  from four seats resumed in their own sessions, which see the diff rather than the whole
  draft. A cold full read is the stronger gate and it has not been run since the ADR
  extraction.
- **`outside` has not returned a clean zero in the same round as the panel.** Round 32 was
  its first zero of the chain; round 33's panel zero came with `outside` a hole.
- **Criterion (2)'s residue stands**, by the frame's own stated limit -- see the three
  refuted above and `r4-attacker-4`.
- **Three fixture oracles the plan's Targets name do not exist yet**:
  `checks/judge-fixtures/expected.json` (Phase 3, added at round 32),
  `checks/merge-fixtures/expected.json` (Phase 6) and `checks/jevterms-fixtures/` (Phase 7).
  A Target a phase creates is a Target and not a placeholder, but the seats have audited the
  plan's claims *about* these files rather than their contents, because there are none.
- **The companions that do exist have been audited only through the plan.** Six are written
  and substantial -- `wiring.md` (744 lines), `worker.md` (350), `verdict.md` (304),
  `merge.md` (276), `local-jev.md` (274), `rows.md` -- plus `checks/report.sh` and eight
  other check scripts. The seats' briefs name the plan as the contract, so a companion that
  drifts from the plan is invisible to them. One such drift was found by hand after round 33
  landed and is recorded below.

## Found by hand between rounds 33 and 35, and not by any seat

**`wiring.md` still says `dispatch.py` takes three edits.** Round 32 folded a finding that
`dispatch.py` holds no run id and made Phase 7's dispatch edits **four** -- the `jev` bind,
the worker invocation, the result normalisation, and `--run` (plan:1267). `wiring.md`, the
companion that carries Phase 7's implementation detail, still heads that section
`## dispatch.py: three edits, not one` (`wiring.md:377`) and enumerates three. An executor
reading the companion for the detail the plan deliberately does not carry would make three
edits and never add `--run`, and the plan's own Validation -- which asserts the dispatched
worker's argv carries `--run` -- would then fail with nothing to point at.

This is the fifth time in this loop that a fold moved the plan and left a neighbour behind,
and the first time the neighbour was a companion rather than another phase. The seats cannot
see it: their briefs name the plan as the contract, so the companion is outside the surface
they are dispatched against. Naming the companion set in the briefs is the structural fix and
it has not been made.

**Also found: Phase 7's `--run` edit breaks a test no Target names.** `run_dispatch` has ten
parameters (`run.py:562-601`) and all four call sites pass the nine required ones positionally
(`run.py:1167`, `:1181`, `:1220`, `:1577`). `test_run.py:2412-2439`
(`test_chase_dispatches_run_concurrently`) monkeypatches it with a `fake` that re-declares the
same ten parameters and forwards all ten positionally, so it pins the signature by duplicating
it: adding a parameter makes the wave call `fake` with one argument more than it declares,
`TypeError` inside the thread, and the test fails at `assertEqual(code, 0)`. Phase 7's Targets
name no file under `tests/`. (`test_intake.py:361 test_f6_run_dispatch_passes_timeout` is an
`assertIn` over `run.py`'s source text plus `WAVE_TIMEOUT == 1200` and does **not** break.)

**One question left open rather than settled alone.** `merge.md:69`'s fixture builds a cluster
whose pointer doc is `"source": "community-reddit"`, a row G19 moves to `status: stub`. Whether
that fixture is stale or correct turns on whether the merge's input set includes shelf history
-- stage 1 cites `run.py:437 url_dup_of_known`, and the shelf keeps a stubbed row's past
documents -- in which case a historical reddit document with a `terminal-url` is exactly the
stage-2 pointer case and the fixture is right. It is not settled here; it goes to the seats.

**The Validation tokens: six of eleven were unsatisfiable.** Every phase's Validation is
that phase's enforcement -- a command and the token it must print -- and six named a token no
script emits. Five phase gates expected `PHASE1-OK` through `PHASE7-OK` while the scripts
print `PHASE1-PASS` through `PHASE7-PASS`; `PHASE8-OK` could not be printed by any file at
all, because the script that becomes `phase8.sh` is today's `phase7b.sh` and it prints
`PHASE7B-PASS`. An executor running any of those six would have had to decide for itself
whether the phase passed. Corrected to what each script emits, with the two gates whose
scripts this plan still creates following the same convention, and Phase 8's Targets now
stating that the rename carries the token with it (**d-ah-20260930-183700**).

This is the self-audit checklist's own item 5 -- *every expected value is tested by the
command itself* -- and it was run against the plan rather than against the scripts. The
sweep that would have caught it is three lines and is now written into the unit's
`confirmation`: extract each declared token and the script it names, then require the token
to appear in that script or the script to be one this plan still creates.

**The dispatch-to-worker CLI: `wiring.md` described a version six flags out of date.** The
three-versus-four edit count was the smallest part. The same section had `--source` for
`--row`, `--question` with the question text inline for `--question-file`, a `--run-dir` and
a `--since` the worker does not take, `--pointers` where Phase 4 declares `--urls`, and
neither `--facets` nor `--deadline-seconds`. Rewritten against Phase 4's two forms verbatim.

Grounding that rewrite surfaced two holes the plan itself carried
(**d-ah-20260930-183300**). `--wave` is **removed** from the query form rather than carried
the way `--run` was: no worker output is wave-keyed -- the material root is
`<run-id>/<source>/<slug>/` and the pointers file is `<run-dir>/pointers/<source>.jsonl` --
`worker.md` reads the wave only as the queries file it is handed, and `run_dispatch` holds a
wave no more than it held a run. And `chase_prep` gains the write of the `--urls` file as
`run.py`'s ninth edit, because Phase 7's Validation asserts that file's contents while
nothing in `run.py` writes one: the plan's phrase that `chase_prep` "already uses the
URL-list form" was doing a declaration's work without being one, which is the placeholder
class this skill forbids outright.

## The instrument defect that makes rounds 20 to 34 weaker than their counts suggest

`outside`'s base brief is a text the session writes once, through `rounds.py add-seat`, and
`rounds.py` appends only that seat's own history to it each round. It was authored at about
round 19 and never refreshed, so its MATERIAL block described the loop as **"70 of the 236
findings a four-seat panel returned over 19 rounds"** -- and 236 over 19 rounds is exactly
this loop through round 19. For every dispatch from round 20 to round 34, `outside` was
triaging fifteen-round-old material, and the 63 panel findings of the worker-deadline,
budget, `jevjudge` and `grade` work were never put to it at all. Its rows 47 to 70 were
almost entirely curl-gate findings, which is why the only world-facing claims it ever saw
were the curl and arXiv ones, and why two of its three refutations were re-raises of items
already folded.

The fix is not in `rounds.py`: there is no command that replaces a base brief, because
`add-seat` refuses a seat already in the loop. The brief was rebuilt from `rounds.json` --
the 63 panel findings of rounds 20 to 34, plus the three still-open `declined` as a separate
block -- with the true dispatch statistics in its budget line, and written into the state
directly; the previous text is kept beside the ledger as
`outside-base-brief.r19-material.md` and the replacement is recorded in the state's own log.
Round 35 is the first round in which this seat has been shown the plan it is auditing.

**What this means for the counts above, stated plainly**: the panel's 293 folds stand, and so
does its zero at rounds 33 and 34. `outside`'s 8 findings and 5 folds were returned against
material that stopped at round 19, so the second wave has not in fact run on the last
fifteen rounds of work, and the loop cannot be called converged on the strength of round 33.

## Rounds 41 to 43: three instrument failures in the seat that finds the world

The four-seat panel returned **zero in round 41 and again in round 43**, and was carried
unchanged through round 42. In the same three rounds the `outside` seat holed three times for
three different reasons, none of them a judgement about the plan. The loop is therefore not
converged on the strength of those zeros, and this section records what the holes were so no
later reading mistakes them for a quiet seat.

**Round 41 — a deadlock in `ask.py`, not a busy app.** `exit 1: ERROR: window 2AE8DED1
already carries a conversation, and --new asked for a clean one`. `claim(fresh=True)` opens a
clean window only when `port_alive(PORT)`, and the owner launches ChatGPT from the Dock, so
`PORT` carries no debug port and every window that exists belongs to a managed
`--headless=new` instance. Once each of the two had answered one prompt, `--new` had no route:
no clean window, `grow()` already at `--max-instances 2`, and the new-window fallback gated on
a port that is never alive. It waited out `--wait` and failed. This was guaranteed to repeat
every round. Fixed in `804e7927`: the fallback walks every reachable port in the order
`claim()` scans them, so the owner's app is still preferred when it does have a port. `File >
New Window` reaches a headless instance too (measured 2026-09-30 on port 9336). Every existing
`--new` test stubbed `port_alive` to always-true, which is why none of them saw it.

**Round 42 — the seat landed and both its findings were `refuted` on quoting mechanics.** Both
carried an embedded newline inside the asserted `text`, which cannot appear literally in a
fetched body, so `verify.py` judged the assertion and not the claim. One was true and was
folded (`d-ah-20260930-201041`, the every-occurrence rule); one was false of the plan as it
stands and was refuted.

**Round 43 — the seat answered, then broke its own envelope.** Its first finding quoted a
man-page sentence containing `("=")`; the unescaped double quotes closed the JSON string at
column 116, so neither the raw nor the control-escaped source parsed, `parse_reply` fell back
to the last balanced object, and the round recorded `missing required keys: findings` over a
reply whose `findings` array was intact. **Both findings were real and were recovered by a
read-only DOM read of the still-open window**, because stdout is gone once the round lands.
`1978da91` makes the failure legible: the hole now names the decode position as well as the
absent key, and says nothing about parsing when the reply did parse. A repair that escapes
stray quotes was **not** attempted — a closing quote and a literal one are not
distinguishable after the fact.

**The two round-43 findings, handled outside the ledger.** The round holed, so `rounds.json`
carries no ids for them and no dispositions could be recorded against them.

- *arXiv's rate limit reaches every machine under one operator's control, so a host-local
  `flock` does not enforce it* — **refuted**: the plan already says exactly this, in the
  Pacing bullet of Phase 4, and names the residue rather than implying the lock covers it
  (`d-ah-20260930-153932`, whose `unknown-then` records the reach and whose `retrigger` names
  the second machine).
- *`curl --url=https://export.arxiv.org/api/query` is not a conforming curl call, so the
  risk accepted in `r10-attacker-1` is not what its note claimed* — **true**, and the note
  has been restated on the measurement. curl 8.7.1 answers that argv with `option --url=...:
  is unknown` and exits non-zero before any request, and its own man page forbids the form at
  `-K, --config`. Clause (b) rejects a string curl also rejects, so the accepted residue is
  empty on this machine until curl here accepts `--long=value`. The decline stands;
  `d-ah-20260930-202102` records the correction, keeps the superseded wording, and carries the
  version `retrigger`. The seat's "(Added in 8.16.0)" attribution is recorded as the seat's
  claim and not as this plan's: it comes from curl.se's current manpage, which the frame
  forbids this session to fetch, and the two local facts settle the question without it.

**What the outside seat's timing says.** Across every round in which it landed, its wall time
is 119s to 318s, median 171s (derived from the dispatch directories' mtimes). The five
`exit 5: TIMEOUT after 900s` holes are therefore not slow replies: 900 is roughly three times
the slowest success, so a run that reaches it is stuck rather than thinking. Lowering
`chatgpt.py`'s `TIMEOUT = 900` would surface a stuck run in a third of the time; it is left
at 900 pending the owner, because it is a shared constant and not this plan's to set.

## Rounds 44-64 — the resumed panel, the cold restart, and what the cap did (2026-09-30 to 2026-10-01)

The per-finding record for every one of these rounds is in
`~/.claude/seats-rounds/exsource-jev-a41e491b/rounds.json`, where each item carries its
`path`, `line`, quoted `text`, the seat's sentence of significance, and the disposition note
written against it. This section carries what the rounds mean, not what they said.

| round | findings | dispositions |
|---|---|---|
| 44 | 2 (`outside`) | 1 folded, 1 refuted |
| 45 | 0 | — |
| 46 | 28 | 27 folded, 1 refuted |
| 47 | 28 | 28 folded |
| 48 | 18 | 18 folded |
| 49 | 7 | 7 folded |
| 50 | 8 | 8 folded |
| 51 | 4 | 4 folded |
| 52 | 8 | 8 folded |
| 53 | 4 | 4 folded |
| 54 | 13 | 13 folded |
| 55 | 1 | 1 folded |
| 56 | 2 | 2 folded |
| 57 | 3 | 3 folded |
| 58 | 0 | — |
| 59 | 30 | 29 folded, 1 declined |
| 60 | 29 | 28 folded, 1 refuted |
| 61 | 33 | 33 folded |
| 62 | 21 | 21 folded |
| 63 | 20 | 20 folded |
| 64 | 20 | 19 folded, 1 refuted |

**Rounds 45 and 58 returned zero, and neither was convergence.** Both were resumed panels —
seats carried forward with their own session history and sent only the dispositions plus the
plan diff. A resumed seat is reading a diff against a draft it has already accepted, which is
the cheapest way to keep a dialogue going and the worst way to find what the dialogue never
questioned. grill-plan's condition is narrower than "a round returned zero": **a freshly
started reviewer — new context, no dialogue history — returning zero on its first pass over
the current draft.** Rounds 45 and 58 do not meet it, and the next cold round proved why.

**Round 59 is the measurement that fixed the standard.** Dispatched `--fresh`, over a draft
two resumed rounds had called clean, it returned **30 findings**. Every round since has been
cold, and each of the six has caught at least one defect a resumed panel sent the session's
own notes could not have seen. In three of the six the defect was in the previous round's
correction — the audit's own repair work is the draft's least reviewed surface, because the
seat that would doubt it is the seat that asked for it.

**What each cold round caught, in one line.**

- **59** — 30 findings. The first full cold read of the ten-phase draft since the phases were
  cut. One `declined` (`r59-attacker-2`), which joins the three earlier declines awaiting the
  owner's read at final review.
- **60** — 29 findings on 19 distinct defects, one refuted. `outside` still finding.
- **61** — 33 findings on 11 distinct defects: the highest count and the lowest distinct
  count, which is what a draft looks like when one wrong interface name is read by four seats.
- **62** — 21 on 12. `outside` returned **zero** for the first time.
- **63** — 20 on 14. Three were contradictions round 62's own folds had created, the sharpest
  being an Acceptance made to require a moved `cut_at` while the same phase's Interfaces still
  said it never writes the file that fixes it. Two were Global Constraints with no
  implementation anywhere — G8's same-length redactor had no module, and the option ceiling
  the plan said the live loop "already" held is absent from `jevjudge.py:250`.
- **64** — 20 on 15, one refuted. Four seats independently found that a cluster-level
  `independence` record cannot decide criterion (1), and that round 63's own fold was wrong in
  the direction that costs a passing run. Two found that `run.py` has a second `--since`
  filter of its own, on `published` alone, writing its record to a file restoration never
  reads. Three found that `set -e` does not reach the left of an `&&` — measured — so a
  `study_present` BLOCK did not stop the proving run, after which `gate.py` downgraded the
  same defect to a decision and the whole Validation block went green.

**The 200-line cap became the binding constraint, and then did its job.** From round 60 the
folds were shaped as much by the cap as by the findings: six phases (2, 3, 4, 7, 8, 9) sit at
exactly 200 lines, so every add in those phases is paid for by a compression in the same
phase, named and measured in the same script. `rounds.oversized_phases` is trusted over
reading, and it caught a 201-line overrun in the same run that wrote it on four separate
occasions. From round 63 the cap started forcing detail **out** of the plan rather than merely
compressing it: Phase 9's per-line run-shape rationale moved to `verdict.md`, and in round 64
the restoration mechanics and the ordering proof's rationale followed. That is grill-plan's
own rule — over the cap, detail moves to a Target file and leaves the command that runs it
behind — applied rather than worked around, and it is the one place the cap improved the plan
instead of constraining it.

**Three measurement disciplines were added by failure, not by design.**

1. **Decode before measuring.** The eight judge fixtures named `*.md` are jev-browser export
   envelopes; `test_jevjudge.py:88` reads `json.loads(...)['page']['content']`. Every number
   taken off a raw read of those files was wrong, and two rounds' figures had to be redone.
2. **Grep the cited unit before citing it.** A ledger id in the plan is a claim that the unit
   carries the measurement; round 64's `r64-refuter-3` found one that did not (`G1` cited for
   a rule about budgets).
3. **Check that a `-1` replacement removes a line.** A two-line passage reflowed into two
   lines is not a compression. The mistake recurred three times across rounds 61 to 64 and is
   now caught by the edit scripts' own delta assertion rather than by the phase span.

**Standing at the end of round 64.** `phases=10 problems=0`; spans
`[163, 200, 200, 200, 110, 83, 200, 199, 200, 126]`, total 2275 lines, none over the cap;
`phase3.sh` passes with 49 tests and the pinned pointer-candidate counts unchanged; the
54-id red baseline is intact. Four `declined` findings await the owner's read
(`r2-attacker-12`, `r4-attacker-4`, `r10-attacker-1`, `r59-attacker-2`), and
`chatgpt.py`'s `TIMEOUT = 900` is still the owner's to change and recommended unchanged.

## Round 65, the reduction pass, and the condition that was removed

Round 65 was the seventh cold round: eight seats, `--fresh`, **18 findings over 9 distinct
issues**, 16 folded and 2 refuted. The distinct count fell below ten for the first time and
refutations went above one for the first time since round 59.

| round | findings | distinct | refuted |
|---|---|---|---|
| 60 | 29 | 19 | 1 |
| 61 | 33 | 11 | 0 |
| 62 | 21 | 12 | 1 |
| 63 | 20 | 14 | 0 |
| 64 | 20 | 15 | 1 |
| **65** | **18** | **9** | **2** |

Five seats found the same thing and they were right about the quantity, not the number.
Rounds 63 and 64 bounded `jevjudge`'s option lists at 255 — the ceiling a `Choice` can
carry — and gave `dates` a trim to the first 254 candidates. The bound that actually fires
is `_ask`'s own: it raises a plain `ValueError` when `len(body) + len(json.dumps(questions))`
exceeds 32000, which is G11's state-plus-question cap. Reproduced on a 16000-character body
of 300 repeated ISO dates: **40558 untrimmed, 36786 after the option trim**, because `dates`
hands one choices dict to both of its questions. One shared character-driven trim replaced
three site-specific option ceilings, and the third site — `primacy`, measured at **29205 of
32000** on the `round-up` fixture with 64 link questions — had been named by nobody.

One seat found the fence's own constant missing. G19 closed with "the list lives in one
constant that Phase 2 writes" and never said what is in it, so an executor would have
invented the SNS host set and every declared check would still have passed. The list is now
in G19: twelve suffixes, nine derived from `canon.py:86-87`, the four sns rows' `route`, and
a scan of the shelf's 1398 rows, and **three — weibo and xiaohongshu — stated as coming from
said 73 and not from measurement**, because nothing in this tree spells them. The cost is
stated where it falls: six shelf rows are x's and wechat's own documentation and the suffix
rule drops those too.

**The reduction pass, measured in lines removed.** 2275 → 2148, **−127**, all of it from the
header and `## Global Constraints`, which went **431 lines for 24 constraints to 304** —
G19 alone 128 to 45, G21 20 to 7, G11 29 to 17, G24 42 to 34, G13 17 to 12, G1 17 to 12.
grill-plan's format spec for that section is "**One line each**". The ten phases came out at
**1681, exactly where they went in**: every phase was already at or near the 200-line cap, so
each of round 65's folds had to be paid for by a compression inside the same phase. That is
the growth the owner asked about, seen from the inside — the cap bounds a phase and bounds
nothing about the document, and the one section it never touched was the one that had grown
26% of the plan. `## Rejected alternatives` was left at 131 lines: one corpse per entry, what
it was and the sentence that killed it, which is the section's whole job.

**And the condition this loop was being held to was removed while round 65 ran.** A peer
session measured the whole record (`d-ah-20261001-161357`): `rounds.py count` **reported
converged ten times** — rounds 16, 17, 18, 33, 34, 36, 41, 43, 45 and 58 — and the loop was
re-opened every time, because grill-plan's convergence bullet carried a second, verb-less
sentence about a freshly started reviewer returning zero, readable as an extra requirement.
It was also unimplementable: `rounds.py` records whether a round resumed and `count_line`
never reads it, so a cold zero and a resumed zero are one verdict to the mechanism. The
fragment is gone; `rounds.py count` is the sole arbiter. Implementing the strict reading
instead was rejected on measurement: of 171 findings from the cold rounds 59–65, **98 quote
text that did not exist when the loop last converged at round 58**, so a cold panel on a
growing document keeps finding things and the only move the loop rewards is the one that
grows it. Over 65 rounds the dispositions are **587 folded against 16 refuted and 4
declined — 96.7%** answered by making the document bigger, and before this one only two
rounds ever reduced it (26 by 159 lines, 48 by 35).

`rounds.py` now prints `surface_line` beside the count: the plan's length, its delta since
the previous round, and how many of the round's findings quote text the previous round did
not have. For round 65 that was **plan 2274 lines | +20 since round 64 | 8 of 18 findings
quote text round 64 did not have (44%)**. The amended bullet says what to do with it: take a
plan that is growing while the panel audits its own repairs **to the owner as a report, not
as a round**. That is why round 66 was not dispatched.

## Round 66: the reduction did not lower the count, and the frame answered the hardest finding

Round 66 ran resumed on 7 of 8 seats and is the test `d-ah-20261001-154437` recorded as the
only one this session can run: does a reduction pass lower the next round's finding count.
It does not. 18 findings over 9 distinct issues became **19 over 10**, and `surface_line`
reported `plan 2147 lines | -127 since round 65 | 16 of 19 findings quote text round 65 did
not have (84%)` — the self-audit share nearly doubled from 44%. The panel spent round 66
almost entirely on the repairs round 65 made, which is what a −127 reduction gives it to
read. Six of the ten issues were defects my own round-65 folds introduced.

`outside` was a **hole**, not a zero — its first loud failure since round 46:
`exit 1: ERROR: window ADFF6DBC already carries a conversation, and --new asked for a clean
one`. That is window contention with the owner's live app, not a selector miss on 26.928, so
it is no evidence either way about the update. The drought's own cause is measured separately
in `d-ah-20261001-163120`: the seat's brief grew 43309 → 72213 characters at rounds 46→48 on
almost no new lines, because the digest keeps every refuted and declined item forever with
the full disposition note attached, and round 46 is where the panel went from 5 seats to 8.

All 19 folded, 0 refuted, 0 declined. The ten issues:

| issue | seats | what was wrong |
|---|---|---|
| `said 73` names no platform | coldread, citation, repro | the enumeration is `said 67`; 73 is the retention fence, so the coverage check had an empty reference set |
| the `in` count | citation, refuter | the plan said six of nine fail; the list as written fails on four — and a correct host extraction made the real figure thirteen of seventeen |
| xiaohongshu *is* spelled | refuter | one shelf row carries `www.xiaohongshu.com` in an `<a href>`; the scan behind the claim read host fields only |
| the trim's serialization | citation, repro | the plan wrote `json.dumps(questions)`; `_ask` uses `ensure_ascii=False`, so on a CJK page the guard measures twice what the trim does |
| the synthetic input never trims | attacker, execute | 90 link lines reach ~20000 of 32000, so the assertion passed with no trim present; 150 is where `primacy` crosses |
| two constants that do not reproduce | refuter, repro | 36786 appeared as both the trimmed and the untrimmed total; `primacy` on `round-up` measures 29208 or ~29249 by URL, not 29205 |
| Phase 6 two vs three | refuter | my round-65 fold set Validation to three members and left Acceptance at two |
| `merge.restored.json` has no reader | assumption, refuter | `run.py` names neither `merge.json` nor `representative`; the second output, the `--also` flag and the null-grade rule served nothing |
| the freeze proof's hole | coldread, attacker, execute | `merge.json` went on the working-tree line and not into the ancestry loop, so a *committed* regeneration after the picks commit passed |
| `handed` and `--precheck` | coldread | both reinstate the pre-run owner hand-off the frame abolished |

The last one is the round's real finding and the frame settles it in the owner's own words:
done_criteria (4) says 「ownerがrun前に手渡すものは無くなったので、渡した件を除外する規定も
要らない」 and 「合格の分母はowner一覧のまま」. Three things had reinstated it — the `handed`
count and its denominator exit, `verdict.py --precheck` reading `owner-picks.json` before the
first wave, and a 17-line `x-leads.json` spec in `verdict.md` that is `handed`'s only
producer and that Phase 10 already removes and asserts gone. `--precheck` could never have
fired: the list does not exist before the run. All three are out
(**d-ah-20261001-165505**), and the stub-row case it escalated needs no escalation — an
unreachable pick stays in the denominator and lands in the 指摘, which is what (4) asks.

Two measurements entered the ledger. `d-ah-20261001-165438` records that the sns host
evidence was measured by the wrong reader: a host-field scan found nine spellings and
concluded weibo and xiaohongshu appear nowhere, while extracting hosts from the full text of
all 1398 rows finds **seventeen**, adding `old.reddit.com` at 31 rows, `developer.zhihu.com`,
`twitter.com` and five more. **Thirteen of the seventeen are not list entries**, so a
membership test misses 76% of the hosts the shelf carries — a far stronger case for the
suffix rule than the plan had. A `grep -rl` count is no better in the other direction: `t.co`
matches 671 rows by substring and appears as a host in 2.

Net: the plan is **2152** lines, +4 on round 65's 2148, with six of the twelve edits removing
lines; `verdict.md` is **294**, down 20 from 314. Phases stay 1681 with none over the cap.
Phase 8 joins Phases 1 and 3 in the re-run set, because 24 committed report fixtures and
`report.sh`'s label map carry `handed`. One thing is recorded and not fixed: `wiring.md`
still carries imperative edits that **build** `x-leads.json` handling plus tests asserting
it, and Phase 4 is the next dispatch, so that removal has to land before it.
