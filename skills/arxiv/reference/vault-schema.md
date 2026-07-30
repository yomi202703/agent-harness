# vault-schema

What a run writes to disk. It lives once here, never copied into a vault.

    <vault>/
      STATUS.md            the owner's question, the aspects, and the settled criterion, verbatim
      predicates.json      the predicate set, one string per arxiv query
      triage-prompt.md     generated from the criterion; what the executors receive
      recs.json            the enumeration: every record, with `via` naming which predicates found it
      batches/batch-NN.json   the enumeration split for the triage agents
      batches/canaries.json   only when `split --canary` was used (toolbox, not standard)
      verdicts.json        one verdict per enumerated id, with one line of why
      unsettled.md         cases the criterion did not decide, for the next criterion conversation
      blocks.json          labeled unsettled sections for the report, {"sections": [{"label", "ids"}]}
      report.md            baked by `report.py`: deterministic rendering of the artifacts above.
                           The handed-over deliverable, and the one that diffs between rounds
      report.html          the same rendering as a page, from the same computed groups, when the
                           owner wants the reaction marks (localStorage; exported as text)
      rounds.json          the walked-back windows, one entry per round
      synth/<flag>.md      the model's reading of one aspect; `synth/_top.md` for the whole set
      raw/arxiv/<id>.*     localized originals, only for ids the owner asks to keep

`git init` at bootstrap: git history is the operation log, and a run's writes show up as a reviewable diff. Vaults never live under the skill (`~/.claude` is a shared tree; a vault there bloats it).

Sections: `STATUS.md` and its `## aspects` block; `verdicts.json`; `unsettled.md`; `recs.json`; `rounds.json`; `synth/` and its two synthesis routes; `closed.html`.

## STATUS.md
Two blocks, both verbatim.

The owner's request as they wrote it, so nothing downstream paraphrases it. Then, under a `## criterion` heading, what the conversation settled: subject, contribution, and the boundaries the owner ruled on. The heading is load-bearing, since `triage.py prompt` reads that section and refuses a STATUS without it. The criterion is the run's contract, and a run that finds itself reasoning from the request instead has lost it.

Its exact text is also what `triage.py split` hashes for approval, so editing it withdraws the owner's approval of the prompt built from it.

## aspects
An optional `## aspects` section in the same STATUS.md, one aspect per line as `- <slug>: <one-sentence definition>`, slug matching `[a-z][a-z0-9-]{1,23}`. It is the set of blocks the in set is read in, so the owner sees a differentiated list rather than one flat one, and it is settled by the owner the way the criterion is: `triage.py` files papers under these, never invents or renames one.

By convention it sits above `## criterion`, so the criterion stays the last section and its extent is unambiguously "its heading to EOF" for anyone adding a section later. This is a convention, not a hash requirement: `_criterion` strips what it captures, so a section added below the criterion does not change the criterion text or its hash (measured: criterion-last, aspects below, aspects above, and a `## want` below all hash identically). What DOES move the hash is a `## ` heading inserted into the middle of the criterion body, which truncates it at that heading -- true of any heading, not of aspects in particular. Editing the criterion text itself is the ordinary way approval lapses, and that is by design.

The section is optional: a vault without it declares no aspects, `triage.py prompt` reports `{"aspects": 0}` on stderr, and every `in` takes the flag `other`. A section heading with no aspect lines under it means the same thing -- no aspects declared -- in every command that reads it.

A line neither tool can read is an aspect the owner declared and the run does not carry, so both ends name it, and both fail.

`triage.py prompt` refuses to write a prompt when a non-blank line inside the section is not a readable aspect, or when a slug is defined twice. It stops before writing because the prompt is what the owner is about to approve, and it must say what they wrote.

`check --aspects` does not raise on a defect in the section -- it is a report, so it lists every defect and then fails. It names both ends explicitly: the paper side as `flag_unknown` (by id, for a paper flagged with a slug the vault does not declare) and the aspect side as `aspects_unreadable` (the raw lines, since an unparsed line has no slug to be reported under) plus `aspects_duplicate` (slugs defined more than once). The aspect side is not implied by the paper side and is the load-bearing half: when no verdict happens to carry the lost slug, `flag_unknown` is empty and the only trace would be that `aspects` is one shorter than the STATUS. Any of them non-empty makes `ok` false. This matters because editing `## aspects` moves no criterion hash, so aspects can be edited after `prompt` and `split` were approved with no gate in between; `check` is the last place it can be caught before handover -- a claim the documented triage step actually delivers, not a latent capability, since SKILL.md's `## Triage the abstracts` passes `--aspects STATUS.md` on the standard `check` line whenever the vault declares aspects.

The one thing `check --aspects` does raise on, before reading anything else, is being pointed at a STATUS that declares no aspects at all -- no section, or a section with no lines under it. Checking against an empty set would report every correctly flagged paper as `flag_unknown`: a caller's mistake rendered as hundreds of findings about the data. A section whose lines are all unreadable is NOT this case -- aspects were declared and this script could not read them, which is a finding about the file, so it is reported in `aspects_unreadable` rather than turned into a caller error.

A verdict missing its `id` is reported (as `extra`, sorting last) rather than crashing the sort, so the report still prints before `check` fails. `check` laying out every defect at once is the whole point of it being a report.

## verdicts.json
    [{"id": "2607.14647", "verdict": "in", "flag": "memory-write", "why": "cross-request draft pruning with a runtime cost table"}]

`verdict` is exactly `in` or `out`. `why` names the mechanism for an `in`, and what the paper is about instead for an `out`; at least twelve characters, never a bare "not relevant". Every enumerated id appears exactly once (canary ids, when the toolbox flag was used, carry one verdict per batch; first counts, disagreement routes to `unsettled.md`). `scripts/triage.py check` enforces coverage, duplicates, hallucinated ids, and empty reasons, and must exit 0 before the result is handed over.

`flag` files an `in` under exactly one `## aspects` slug, or `other` when none fits; an `out` carries no `flag`, having been discarded. It is checked only when `check --aspects <STATUS.md>` is passed, which reports `flag_missing`, `flag_unknown`, and `flag_on_out` by id and fails the run. All three count papers, not verdicts, so a canary read by three batches counts once and the numbers read on the same scale as the rest of the report. Opt-in on purpose: vaults frozen before aspects existed carry no flags and still verify. An unknown slug is reported, never normalized -- normalizing would let the script rewrite an aspect the owner defined.

The `why` on an `out` is the expensive field and the load-bearing one. It is the only record of what was discarded, and it is what makes a filter auditable rather than a black box that returned a shorter list.

## unsettled.md
One entry per case the criterion did not decide: the id, the call that was made, and one clause naming the gap in the criterion text rather than the paper. A gap named as "the criterion does not say whether training-time compute counts" is reusable; "this paper was hard" is not.

This file is the input to the next criterion conversation, so it is written even when the run is otherwise clean.

## recs.json
Written by `trawl enumerate`. Each record carries `id`, `title`, `abstract`, `comment`, `categories`, `published`, and `via`, the list of predicates that returned it. `via` is what makes per-predicate yield computable after triage without re-reading anything.

Records are unioned across predicates before batching, so one paper is judged once. Date windows within a predicate are disjoint by construction; the overlap lives across predicates, and one union at the end removes all of it.

## rounds.json
    {"rounds": [{"n": 1, "since": "2026-07-20", "until": "2026-07-20"}]}

One entry per round the run walked back through, recording the window each covered. Written by `scripts/walk.py`.

A round's records merge into `recs.json` and `verdicts.json`, and its `gross`/`unique` add into `manifest.json`, because those two counters are what the page's reduction trail means: the whole vault, not one run. `since` and `until` do NOT move. They are the original sweep's declared span, `walk.py` reads `since` as the oldest day already covered, and advancing it would send the walk back into days the vault already holds. A round that is swept but not merged is worse than one never run: its window is recorded as covered, windows are disjoint, and nothing ever sweeps those days again.

The walk starts at the manifest watermark and reaches no further back than `REACH_DAYS` (120) from it, inclusive of the watermark day. Both `next` and `record` enforce that floor, so stepping by hand does not go around it. It is measured from the watermark rather than written as a date: a calendar floor is correct the day it is typed and then quietly becomes permission to reach a year back, which on a freshness-driven subject is the failure it was added to prevent. Being in days rather than rounds, it also holds under any `--step-days`. The floor bounds the round count too, since the windows are disjoint and at least a day wide.

## synth/
One md per aspect flag, named for the slug the verdict carries (`synth/memory-write.md`), plus `synth/_top.md` for the set as a whole. This is the only model-written prose on the answers page that is not a card field, and it is interpretation: nothing in it is verified against an original.

What IS mechanical is who it may cite. A paper is cited as `[[2607.14256]]`, and `answers.py --synthesis-dir synth` fails, exit 1, naming the file and what it cited, on any of:

- `bad_citation` -- the brackets hold something that is not an arxiv id: a version suffix, padding, an obsidian `|alias`, a digit too many, nothing at all.
- `no_card` -- well-formed, but no card was read for it, or its card file was missing.
- `rejected_card` -- a card whose spans failed verification.
- `unbracketed` -- an arxiv id written in prose. It cites a paper while going around the check, so it is reported, not ignored.
- `unclosed_citation` -- a `[[` with no `]]` after it, which parses as no citation at all.
- `not_scanned` -- an entry under `synth/` the scan does not take (see below).
- `unreadable` -- an md that could not be opened or decoded (a non-UTF-8 file, say). Reported, not raised: from the reader's side the outcome is the same either way, the text is not on the page.

The check runs on both routes: under `--check`, and again on the way to the page, where a problem means no html is written at all. A gate that only fires under `--check` is not a gate, because the page is what the owner reads. This is the one place the page is refused rather than annotated: a card's failed span rides along as REJECTED because the rest of the card still stands and the reader can see what broke, while a synthesis paragraph rests its whole argument on its citations, so it is stopped instead of shipped.

In these files `[[ ]]` is reserved for citations and cannot be used for anything else: every closed pair is judged as a citation, so an obsidian note link or a literal `a[[0]]` fails the run. That reservation is what makes the other two shapes findable. A closed pair is taken whatever it holds -- any length, newlines included -- and then judged; an unclosed `[[` is a broken citation rather than prose, since nothing else may write those characters; and an id outside brackets is a citation that skipped the check. All three are reported. A guarantee that holds only while the writer cooperates is not a guarantee, and the writers here are models: text written as a citation and silently dropped is the failure this layer exists to prevent, while a bounded or bracket-only pattern reopens it for exactly the cases nobody thinks to test. A citation broken across lines is collapsed in the report, so one problem is still one line.

Cite the bare id, without a version: `[[2607.14256]]`, not `[[2607.14256v1]]`. A card is filed under the bare id, so a versioned one inside brackets is a `bad_citation` while a versioned one in prose is an `unbracketed` mention. The two reports point at the same fix, and it is this line.

The bare-id detector is `(?<![\d.])\d{4}\.\d{4,5}(?:v\d+)?(?!\d)(?!\.\d)`. Never `\b`: Python's `\w` is Unicode, so `\b` does not fire between `2607.99999` and `は`, and for four review rounds every id written in ordinary Japanese walked past the check while the space-separated English form was caught. What the anchors refuse is only the numeric: a digit against the id, or a dot with a digit behind it. A sentence's closing period is not part of a number, so `See 2607.14256.` is a mention -- the commonest shape in English, which the content layer is now written in, and the second boundary bug this detector had. A `vN` suffix is part of the shape on this side only, so that a versioned mention is still found; inside brackets the same suffix is a `bad_citation`, since cards are filed under the bare id.

Closed pairs are struck out with a space before this runs, never deleted. Deleting them joins whatever sat on either side, and that seam both hid mentions (`2607.14396[[2607.14256]]5` read as one long number, so a rejected paper's id reached the page unremarked) and invented them (`1234[[2607.14256]].5678` reported `1234.5678`).

It is a shape, not an oracle, and it is worth knowing both ways it is wrong.

- False positive: a prose decimal that happens to read `1234.5678` is reported as `unbracketed`. The writer rewords it. Full-width digits around an ASCII dot (`２６０７.１４２５６`) are reported too, since Python's `\d` is Unicode; with a full-width dot as well, nothing matches. Both err closed -- one names a line to fix, the other is not an id anyone can resolve -- and the writer types ASCII.
- False negative: a truncated id (`15535`) has no dot and cannot be found by anything -- the reason the old `--synthesis` route below cannot be brought under the gate. A number that is not id-shaped is not reported either, `2607.999999` (six digits after the dot) being the near miss; it also is not a citation.

So: a bare id in this file is usually caught, and "usually" is the honest word. What the gate does guarantee is narrower and mechanical -- no `[[...]]` citation reaches the page unless a verified card backs it -- and the prose detector is a second net under it, not a proof that every mention was seen.

`--synthesis-dir` is optional; a directory named through it is not. Omitting the flag skips the citation check entirely (vaults frozen before it existed still verify), but a path that is not a directory, or one that cannot be listed, ends the run naming it, before a single synthesis file is read. Reading a misspelled path as an empty layer would return green having checked no citation at all. An existing `synth/` with no `.md` in it does report `{"synth_files": 0}` and exit 0: empty is not a failure.

The scan is one level deep and matches `.md` case-sensitively, whatever the filesystem does about names. Everything else directly under `synth/` -- a subdirectory, `x.markdown`, `_TOP.MD`, a dangling symlink -- is reported as `not_scanned` rather than passed over, because a section the author wrote must not drop off the page without a word. Dotfiles are the one silent exclusion, for `.DS_Store`.

The page splits the two layers by eye as well: each md becomes an `<h2>` section on a panel background, headed "解釈。根拠は下のカードの検証済み引用のみ", above the card bodies whose mechanism, quotes and numbers are verified or machine-extracted. The older single-file `--synthesis` block wears the same panel background, since it is interpretation too, and a background that means "interpretation" on one block and nothing on the other teaches the reader the wrong rule.

### The older `--synthesis` file is not checked
`--synthesis synthesis.md` renders its file verbatim and no citation in it is checked -- not the ids, not the brackets, nothing. It predates this gate and survives only so that vaults frozen before the closed line keep baking. Those files cite in prose (`最有力 2607.16851 (AgentBrew)`) and even truncate ids to a suffix (`残り(15535/15257/...)`), which no pattern can resolve back to a paper, so putting them under the gate would break the vaults the flag exists to serve. The trade is: that route stays unchecked, and it is named here rather than left to be discovered.

New runs do not use it. A page the owner reads goes through `synth/`, where every citation is machine-checked and a bad one stops the bake.

### File names under `synth/` also answer to `## aspects` (4b)
Independently of citation checking, `bake.py` (below) checks the file name itself: every `synth/<name>.md` other than `_top.md` must have `name` matching a slug declared in STATUS.md's `## aspects` section. This is a different failure from a bad citation -- a typo'd observer file (`memroy-write.md` for the declared `memory-write`) parses and cites cleanly, renders as an ordinary-looking section, and the real `memory-write` aspect silently gets no synthesis at all. Nothing about citations catches that; only checking the name against the declared set does. A vault with no `## aspects` section at all (this schema's own optional section, see above) declares nothing to typo against, so the check is empty there, not a hard failure -- see `bake.py --check`'s third gate below.

## closed.html
Baked by `bake.py`, the owner-facing terminal artifact of the closed line: one page per vault, produced from `recs.json`, `verdicts.json`, `manifest.json`, `cards/*.json` and `synth/*.md` with no model in the assembly path (the cards and the synthesis are model-written upstream; the page itself is rendered deterministically, the same discipline `report.py` and `answers.py` already keep).

    bake.py VAULT [--ids pilot10.json] [--synthesis-dir synth] [--out closed.html] [--check]

`--check` and `--out` are two different modes, gated differently on purpose:

`--check` is the strict health gate the unattended loop reads to decide whether to stop: it writes no page, and it exits 0 only when all three of the following are clean, exiting 1 and naming every reason otherwise.

1. Every card verifies -- zero rejected, zero missing (`verify()`, imported unchanged from `answers.py`; `bake.py` does not re-implement span checking).
2. `cite_check(synth, cards)` (also imported from `answers.py`) reports zero problems: every `[[id]]` under `synth/` resolves to a verified card, exactly as it does for `answers.py --synthesis-dir`.
3. Every `synth/<name>.md` file name matches a declared aspect or `_top` (4b, above). Zero problems on a vault with no `## aspects` section, since there is nothing declared to typo against.

`--out` writes the page the owner actually reads, and it is looser on gate 1: like `answers.py`, a card with a failed span rides along on the page labeled `検証却下` (or `カード欠落` if the card file is missing) because the rest of the card still stands and the reader can see what broke at a glance -- refusing the whole page over one bad quote would silently drop every card and the synthesis with it, and the owner reading only `closed.html` in an unattended loop would never see why. `--out` still refuses to write when gate 2 or gate 3 fails: a bad citation or a misnamed synth file poisons the synthesis every card sits under, so those stop the bake exactly as they stop `--check`.

With no `--ids`, `bake.py` bakes every card already read: the id set is every `<id>.json` under `cards/`, sorted, not a named slice (unlike `answers.py`, whose `--ids` is required). Pass `--ids` to bake a subset.

The page groups by meaning when the vault gives it something to group by: a `## aspects` section AND at least one card carrying a `flag`. Then `synth/_top.md` leads as the whole-set synthesis, and each declared aspect becomes one section in declaration order -- its one-sentence definition, its own `synth/<slug>.md` if written, then only the cards filed under it (tier-sorted within the group). A declared aspect that has no cards and no synthesis is skipped rather than shown empty. Any card whose flag is absent or names an undeclared slug falls into a final `other` section: shown, never dropped. Without aspects or without any flagged card there is nothing to group by, so the page keeps the flat shape (one synthesis, then every card under `検証済みカード`).

The card's `flag` is the answers-layer counterpart of the triage verdict's: `cards/<id>.json` carries `"flag": "<slug>"` naming which declared aspect the read paper belongs to. It is what the page groups on, so a vault can group its read set even when the triage layer's in-set is not yet flagged.

The page opens with the reduction trail and the effective window, both read off `manifest.json` and `verdicts.json`, never a declared count and never a model:

- `enumerated` = `manifest["gross"]`, falling back to `sum(manifest["predicate_hits"].values())` when the field is absent (a manifest from a run older than that field).
- `unique` = `manifest["unique"]`, falling back to `len(recs.json)`.
- `in` = the count of `verdicts.json` entries with `verdict == "in"`.
- `読んだ` = the number of cards read (the length of `--ids`, or of the `cards/` glob with no `--ids`).
- The window shown is `manifest["since"]..manifest["effective_until"]`, never the declared `until` -- the same reason `report.py`'s header does this (report.py:277-280): arxiv announces on a delay, so the declared window's trailing days were not yet indexed at sweep time.

Below the trail: one interpretation section per `synth/*.md` file (`_top.md` first, general to specific, the same order `answers.py --synthesis-dir` renders them in), then every read card, tier-sorted (`answers` -> `partial` -> `off`), with markup identical to `answers.py`'s own cards -- mechanism, verified quotes, refutation, fit reasoning, machine-extracted numbers, transplant note, and links to the localized md/pdf so checking any claim costs one click. The chain shape measured for this closed line is `parallel` (decisions 2026-07-22): one independent card per paper plus one post-hoc synthesis, never a per-aspect nesting of cards under their own synthesis.

## Frozen vaults
A vault may carry a per-question ledger of `reinforce | refute | update` lines with verbatim spans, and source nodes carrying `verdict` / `grounding` / `refute` / `refute_by`. That layer is no longer written. Read such a vault as-is; do not migrate it and do not produce that shape in a new run.
