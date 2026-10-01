---
name: grill-plan
description: Turn a settled grill ledger into a cold-executable implementation plan through research and repeated review; not for requirements discovery or execution.
---

# grill-plan

Turn a settled frame into a plan an executor can run to the end without coming back.

The plan's job is not to describe the work. It is to remove every reason to stop. The skill's own convergence works the same way: the draft is not done when it reads well ── it is done when a fresh reviewer can find nothing in it, and accepted only when the owner says so.

## Invariants

- Input is a live grill slot table whose gate passes and whose ledger carries no live question. No table, or an empty slot ── STOP, send the owner to `/grill`.
- Frame questions belong to grill. The moment planning surfaces a split that would change outcome, constraint, out_of_scope or done_criteria, STOP and take it back to grill as readings, never settle it here. Round-trip as many times as it takes.
- Escalation is stage-asymmetric. While drafting and auditing, a design split where two survivable options produce materially different plans goes to the owner as options plus the visible condition for choosing ── the planner does not settle it alone; unilateral mid-plan choices are how plans tilt. The executor of an accepted plan is the mirror image: a polished plan runs fully automatic, and it comes back only for a hole or an irreversible operation.
- Convergence is mechanical and counted by a script, never by reading: the audit ends when a round moves the draft no further (`rounds.py count`) ── either the seated reviewers returned nothing, or nothing they returned was worth folding. That verdict is the whole condition, and nothing is added to it by reading. This bullet used to carry a second sentence after it ── a freshly started reviewer returning zero on its first pass ── which was a fragment with no verb binding it to the first, read either as an extra requirement or as a gloss on the script's verdict, and the strict reading is why the exsource-jev loop ran 65 rounds: `rounds.py count` said converged ten times and the loop was re-opened each time, while 57 of those rounds ran resumed seats, so the condition the fragment named was first actually tested at round 59 against a plan that folding had grown from 1049 lines to 2049 (d-ah-20261001-161357). `count_line` is also the only thing that can judge it: `rounds.py` records whether each round resumed or went cold and the counter never reads that, so a cold zero and a resumed zero are the same verdict to the mechanism. Read `surface_line`'s two numbers beside the count ── the plan's length with its delta, and how many of the round's findings quote text the previous round did not have ── and take a plan that is growing while the panel audits its own repairs to the owner as a report, not as a round. Acceptance is the owner's: present the plan and the audit trail and wait. Never start executing. `rounds.py count` now reports one stop condition of its own on top of the fold verdict: when EVERY finding that quotes the plan stands on text the previous round did not have, the round found nothing about the draft the loop was opened to audit, only about its own repairs, and the count line says so and hands the decision to the owner. The boundary is `all`, and no percentage threshold is written anywhere, because the record will not calibrate one: measured 2026-10-01 over every loop directory under `~/.claude/seats-rounds`, n=210 rounds that had a previous snapshot and at least one quoting finding, the median round sits at 57% and 50 (23%) sit at exactly 100% while only 6 more fall between 90% and 100% ── the mass is at the boundary, not spread near it. Folding onto a phase already within reach of the per-phase cap also warns now, because that fold is paid for by packing the phase tighter rather than by moving detail to a Target (d-ah-20260929-215049).
- seats is this stage's instrument. Never dispatch a Fable agent; research subagents name a non-Fable model explicitly.
- No dependency on the superpowers plugin, by content or by reference.

## Input gate

The frame is the slot table grill left for this working tree. The table is keyed to the tree, not to the conversation: its state slug is the git toplevel's basename plus a hash of that path, plus the pane id when `HERDR_PANE_ID` is set. Run the gate from the same tree the grill session ran in ── from any other repo it prints `gate: no live slot table here`, and a settled frame looks unsettled. When the tree is in doubt, `ls ~/.local/state/agent-harness/grill/` lists the live tables by slug.

```bash
G=~/.claude/skills/grill/scripts
python3 $G/gate.py                  # must pass; prints the four filled slots
python3 $G/slots.py q list --live   # must print no row
```

If the second command prints any row, STOP: the frame still carries live questions ── send the owner back to /grill. No rows means the frame is settled; proceed.

gate failure, an expired table, or no table at all means the frame is not settled. Do not reconstruct it from conversation memory and do not fill slots yourself ── both are the self-advance this line exists to prevent.

The gate also refuses a table whose outcome or done_criteria names only a category (no concrete instance) ── send that back too; a plan built on a category word inherits both of its readings. Before drafting, read `python3 $G/slots.py said --list`: the owner's recorded words are the only source a proper noun in the plan may cite, and the slot table is the planner's reading of them, not the words themselves. Read `python3 $G/slots.py readings --list` beside it: each marked reading is the reading the grill session proceeded on, a session's choice and not the owner's word unless a later `said` entry confirms it ── a plan sentence that rests on a marked reading cites the said entry that confirmed it, or carries the reading as an open doubt. What this stage still cannot see is a table that passed the gate on a misread (d-ah-20260906-003): the seats audit checks the plan against the table and the more faithful the plan, the more precisely it is wrong. Before the first draft, reconstruct the frame with a seat that is not shown the slot table: `python3 $G/frame_doubt.py brief --paths <p1,p2,...> [--out FILE]` prints `seat: <id>` on the first line and the brief below it; dispatch with `python3 skills/seats/scripts/dispatch.py --briefs <json> --dest <dir> --cwd <grill cwd>` where the briefs JSON is `[{"seat": "<id>", "brief": "<text>"}]`; then `python3 $G/frame_doubt.py diff <seat-result.json>`. A non-zero diff sends the planner back to grill with each live-only name as the next hypothesis.

## Research

Before drafting, ground every phase in primary sources: the repo, its docs and decisions ledger first, the web when local has nothing. Delegate breadth to read-only subagents (non-Fable, model named at the dispatch site); keep judgment grounded in files you opened yourself. Never conclude from a line snippet, and never report a number measured once ── re-derive it by a second route before it enters the plan.

When a phase rests on what exists outside the repo ── prior art, a library or model to adopt, how others shipped the same thing ── the instrument is exsource (`~/.claude/skills/exsource`), not an ad hoc web search by a subagent. Check the shelf first (`python3 ~/.claude/skills/exsource/scripts/shelf.py search --shelf ~/Projects/exsource-shelf --question <q> --classes <csv> --out <file>`): it holds every document earlier runs adopted, graded, with the run that found it. Run a fresh sweep (`run.py new … --since <date>`) only when the shelf has no precedent, and cite adopted rows by id in the plan's phase; a shelf row is a primary source with its own trail, a subagent's summary is not. ChatGPT's search layer is one of exsource's routes (`web-chatgpt`) and is reached that way, never by asking the app directly from this skill.

## Output

`<repo>/_dev/plan/<topic>.md`. It persists. TODO is cut from it and never flows back into it. What a finished phase taught goes to the decisions ledger, not back into the plan.

## Required header

Every plan starts with this, filled in:

```markdown
# <topic> implementation plan

**Goal**: what comes into existence, in one sentence.
**Approach**: the route taken, two or three sentences.
**Input frame**: the grill slot table's four items copied verbatim (outcome /
constraint / out_of_scope / done_criteria). Every sentence in the plan traces
back to one of these four.

## Global Constraints

<Repo-wide requirements that bind every phase: version floors, dependency
limits, naming and copy rules, paths that must not be touched, behaviour
that must not break. One line each, exact values copied verbatim from the
slot table. Every phase's requirements implicitly include this section.>

## Rejected alternatives

<Rejected alternatives, one entry per rejected approach: what it was, and
the sentence that killed it. Frame-level rejections are copied from the
grill session; plan-level rejections are added here as drafting surfaces
them. An executor who cannot see the corpses will re-invent one of them
mid-run.>
```

## Phase structure

Each phase carries all of this. A phase missing any of it is not ready to execute.

```markdown
### Phase N: <name>

**Targets**: every path this phase touches, listed (create / modify / test kept apart)
**Interfaces**:
  - Consumes: what it takes from earlier phases. Exact names and types or formats
  - Produces: what later phases rely on. Exact names and types or formats
**Acceptance**: what visible result means this phase succeeded
**Validation**: the command to run and its expected result ── decidable by
machine, and short enough to read in one breath. A check that needs a program
names the program in Targets and calls it here (`python3 scripts/check_phase3.py`
→ `PHASE3-OK`); the program is code in the repo with its own tests, not a
heredoc in this document
**Escalation**: when the executor of this phase may call a human. Only an
operation git cannot undo, and a hole in the plan. Everything else runs on the
alternatives below
**When it does not work**: as the "Alternatives" section below requires
```

Interfaces exist because an executor sees only its own phase. It learns the names and shapes its neighbours use from this block and nowhere else. Validation is the phase's enforcement: a checkable command, not a sentence. Escalation names its criteria per phase so "ask a human" cannot become the default alternative.

## Task right-sizing

A phase is the smallest unit that carries its own validation and is worth a fresh reviewer's gate.

- Fold setup, configuration, scaffolding and documentation into the phase whose deliverable needs them.
- Split only where a reviewer could meaningfully reject one phase while approving the one next to it.
- Each phase ends with an independently checkable deliverable. Do not split by technical layer.
- **A phase is capped at 16,000 UTF-8 bytes, and the cap is the split trigger** ── the same two-tier rule the owner's doc governance already applies to the state layer, which plans never inherited. Over the cap, the phase splits, or detail moves to a Target file and leaves the command that runs it behind. Bytes by owner ruling 2026-10-01 (「行数制限じゃなくてバイト数制限をかけた方が良い」), replacing a 200-line cap. A line count caps a quantity that varies tenfold for the same number: measured 2026-10-01 over n=21 plans carrying `### Phase` headings under `_dev/plan/` and `_dev/archive/plan/`, each plan's largest phase runs from 52 to 500 bytes a line, so the line cap admitted a 74-line phase of 36,987 bytes (grill-question-ledger.md) with 126 lines to spare, and admitted `doc-ops-skill.md` ── one of the three plans it was derived to catch ── whose longest phase is 194 lines and whose heaviest is 165 lines holding 57,961 bytes. 16,000 is where 200 lines sat for a plan written in English: the two phases that ended the old regime exactly at the cap measure 15,920 and 15,851 bytes, both about 79.5 bytes a line, and it is also the widest gap in the corpus near that point (15,920 below, 17,653 above). Bytes rather than characters because the reviewer is a model and what it pays is tokens: Japanese is about one token a character and three UTF-8 bytes, English about four characters a token and four bytes, so bytes track tokens across both within about a third where `chars/4` is out by four on Japanese. This is not a re-expression of the old cap and does not reproduce its clean separation ── by bytes the healthy and pathological sets overlap, `exsource.md` holding 35,732 bytes in a phase the record calls converged against `rika-chan-retirement.md`'s 25,500 ── it is stricter, and the plans it newly refuses include the one the line cap was built for and let through. A cap nothing enforces is the cap that was missing here, so `rounds.py run` refuses to dispatch over a plan that breaks it.

## Alternatives: what makes the plan runnable

For every phase, write what to do when the phase does not work, before it is run.

- The condition is visible and checkable, never a feeling: `fall back to grep where rg is absent`, `move to a second name where the work path collides`.
- Prefer an alternative implementable inside the plan without collision. Waiting for a human is the last resort.
- A phase that carries a judgment gets a list of options, each with the visible condition that selects it. A straight-line phase gets one alternative; do not pad the obvious.
- Only when there is genuinely no alternative, put a gate there and say so.

## Do not stop for anything reversible

This binds the executor and belongs in the plan, not only in the executor's head.

- Reversible means git-revertable: committed and revertable from history, or mechanically undoable within your own changes. Reversible choices are the executor's. Decide and keep moving.
- Escalate only for what git cannot undo (outward sends, deleted history, exposed private data) or a hole in the plan ── a decision the plan does not cover.
- A hole comes back as options plus the visible condition for choosing, never as "what should I do?". A hole means the plan is incomplete: it returns here, and a frame-level hole returns to grill.

## No placeholders

Every one of these is a plan defect. Never write them:

- `TBD`, `TODO`, `fill this in later`, `details covered elsewhere`
- `handle errors appropriately`, `add validation`, `cover the edge cases`
- `write the tests for the above` with no acceptance and no validation command
- `same as Phase N`: repeat it; the executor may read phases out of order
- A step that says what to do without saying how it is checked
- A reference to a path, value or interface no phase defines

Complete code listings are not required. Exact paths, exact values, the command to run and the expected result are.

**The plan carries decisions; a Target carries the implementation of one.** This is the line the rest of the document rests on, and it is not a style preference ── an adversarial reviewer finds in proportion to the falsifiable detail you show it, so every line of implementation pasted into a plan is attack surface that generates findings, each of which is answered with more implementation. A validation written as `python3 scripts/check_phase3.py` → `PHASE3-OK` has almost none; the same check written out has one per line. Measured 2026-09-24 on the doc-ops plan: 4838 of 5427 lines were inlined validation scripts, none of which ever became a file ── all nine were `python3 - <<'PY'` heredocs, run once from a paste, never committed, never tested, and audited for 54 rounds as though they were a specification. Code belongs where it can be linted, tested and diffed. What goes in a plan is the command and what it must print.

## Self-audit before the seats see it

Run this yourself against the slot table. A draft that fails its own checklist wastes a seat on what you already knew.

1. Coverage: walk each slot and each decision inside it. Point to the phase that carries it. List gaps.
2. Placeholder scan: search for every pattern in the section above. Fix in place.
3. Interface consistency: do the names, shapes and paths used in later phases match what earlier phases declare?
4. Constraint binding: does every phase a Global Constraint touches actually state it?
5. Validation decidability: every expected value is tested by the command itself (`[ "$a" = "$b" ] && echo MATCH`), never printed for a reader to compare. No expected count that another session or the calendar can move ── a registry size, today's date ── unless the command derives it. Alternation is `grep -E`; BSD grep does not read `\|`. A pipeline returns only its last command's status, so `prog | grep -q X` passes while `prog` itself dies: write the output to a file, then check the file. Measured 2026-09-30 on the doc-script-gate plan ── three Validation lines piped `check.py --list` into `grep -qE`, and all three survived a five-round seats audit unfound, because a pipe hides exactly the failure a Validation exists to catch.
6. Quoted facts: a sentence attributed to a source file is quoted with the file named, and a claim that a source lacks something is checked with grep before it enters the plan. Paraphrase is where the citation seat finds its work.
7. Proportion: is any phase's validation bigger than the thing it validates, and is any phase over the 16,000-byte cap (`python3 -c "import sys; sys.path.insert(0, '<seats>/scripts'); import rounds; print(rounds.oversized_phases(__import__('pathlib').Path('<plan>')))"`)? Both are the same defect seen from two sides, and both are fixed by moving implementation to a Target, never by writing the check more densely. Do not eyeball it by length: the cap is bytes precisely because a short phase of long lines reads small and is not.

## The audit: reviewer generations

The draft is then attacked by outside reviewers dispatched through seats (`~/.claude/skills/seats`). The unit of the audit is a generation, not a throwaway round: a reviewer is kept until its doubts run out, then replaced. You fix or refute; the reviewer only finds.

```bash
S=~/.claude/skills/seats/scripts
python3 $S/catalog.py list                                                    # seat ids; pick by the doubt, not the name
python3 $S/rounds.py open --plan <plan> --seats <a,b,c,d> --brief-file-for <seat>=<brief> ...   # once
python3 $S/rounds.py run                                                       # every round: briefs → dispatch → land → count
python3 $S/rounds.py disposition --ids <id,..> --as folded|refuted|declined|owner --note "..."  # every finding, before the next run
python3 $S/rounds.py count                                                     # the line you act on; exit 0 only at zero
```

The runtime is chosen before the first round, not defaulted: seats refuses a dispatch that names none. `SEATS_DEFAULT_RUNTIME` in the environment is the standing answer, and `rounds.py run --dispatch-arg --runtime --dispatch-arg <name>` overrides it for one loop. Whichever it is, `rounds.py run` prints `[seats] runtime <name> (<vendor>)` and `[seats] contrast <seat>: <name>` before any worker starts ── read the second line, because the seat that exists to disagree is the one worth checking landed off-vendor.

`rounds.py` is mandatory from the first dispatch (seats SKILL.md, "Rounds"). It counts what landed, refuses the next round while a finding has no disposition, resumes each seat's session with the diff (or compacts the history into the brief where the runtime cannot resume), and its Stop hook (`rounds_gate.py`) keeps injecting "N findings — not zero, do not stop" into this session until the count is zero. Do not call `dispatch.py` directly inside an audit.

`briefs.json` is `[{"seat": "<id>", "brief": "<text>"}]`. Every brief names the plan path, this file as the contract, and the output shape: findings each with one `text_at` assertion (path, line, exact text) and one sentence of significance, `findings: []` when nothing remains. One `--dest` per dispatch (`g1`, `g1b`, `g2`…) with its briefs kept beside it; dispatch writes one JSON per seat plus `ledger.json`, and the findings sit under `payload.findings[]`. A four-seat generation over a long plan runs 15 to 30 minutes ── run it in the background and fix when it lands. A first generation that has earned its keep: `coldread` for coverage, `assumption` for the interfaces, `attacker` for the validations, `citation` for the quoted sources, and `external` because seats now refuses a first wave without it ── those four all read the plan and the tree, so without a seat that reads the world the generation can only establish that the plan agrees with the repository that produced it. Measured 2026-10-01 over every loop directory under `~/.claude/seats-rounds`, n=20 loops and 281 rounds: all four appear together in 17 and `external` in none, and ten of the seventeen seats have never been dispatched at all (count the directories, not `registry.json`, whose rows `close` pops). Omitting it needs `rounds.py run --dispatch-arg --without-external --dispatch-arg "<reason>"`, and the reason is then in the run's own command line.

- A generation is the seats that opened the loop, worked until they return zero. Keep the same seats in dialogue: they find, you fix in the draft or refute against primary sources, you record each disposition, `rounds.py run` sends them the diff of dispositions ── repeat until the count line says zero. Their memory is their own session: `rounds.py run` resumes every seat whose runtime is resumable where it stopped and sends only its previous findings with dispositions plus the plan diff, with that runtime's auto-compact variable pinned under its token cliff (seats SKILL.md "Rounds"; measured 2026-09-02, seats `reference/rounds-resume.md`: resumed seats at about half their fresh cost, a resumed refuter at a fifth, findings held). A seat whose runtime cannot resume gets the digest brief instead (older rounds as counts, refuted items kept one line each, the last round in full). The session never writes either by hand and never passes `--fresh` to save money: that form re-reads the whole plan.
- Not every fix is yours to pick, and not every true finding is worth its fix. A forced correction is applied (`folded`). A design choice ── two survivable options, materially different work ── goes to the owner as options plus the visible condition before either is written into the draft (`owner`; stage-asymmetric escalation, see Invariants). A finding that is true, whose remedy would add more weight than the risk it removes, is `declined`: the note names the risk being accepted and why the fix costs more, the seat that raised it is told the two things that would reopen it, and the owner reads every one at final review. **Reach for `declined` whenever the fix is another guard against the plan's own executor or its owner** ── a check that the observation you were handed was not forged, that the log line was not written by hand ── because those grow without limit and the trust they replace was never the plan's to withhold. Measured 2026-09-24 across all 17 loops: 2132 findings folded against 65 refuted, so 96% of everything ever raised was answered by making the plan bigger.
- What the dialogue settled stays in the dialogue and the trail. Do not write rebuttal prose into the plan to pre-empt future cold readers ── that is how plans bloat until no reviewer can lift them.
- The first generation's first doubt is always coverage: walk the slot table and the plan side by side and assert every gap ── a slot sentence no phase carries, a phase no slot justifies.
- The world is a doubt the seated reviewers cannot check: after wave 1 lands, add seats' `outside` seat (runtime `chatgpt`, the owner's signed-in ChatGPT desktop app; how it is reached is chatgpt-app's business, not this skill's) as a second-wave seat on the panel's findings with the seat names stripped, per seats SKILL.md "The second wave". Its rows carry no tool list, no model pin and no cost; each URL it names comes back as a `url_resolves` assertion that `verify.py` fetches and judges, so its rows are counted like any seat's, and a `refuted` there means the page did not say what the seat claimed.
- Do not replace a seat that is still finding. A new seat is added, not swapped in, and only for a doubt the seated ones cannot check (an execute seat on the commands the plan calls checkable, a primary seat for a web fact); it joins the loop through `rounds.py add-seat --seat <id> --brief-file <f>` and is counted from the next round. Seats sit in parallel within the loop; they share its convergence, not a round count.
- Brief economy: after a reviewer's first pass, scope every dispatch to the diff since it last looked plus the contracts that diff touches, and tell the seat to keep findings terse. Line numbers move with every fix, so tell a re-dispatched seat to re-locate by text. A reviewer made to re-read an unchanged whole is budget spent re-deriving silence.
- Converged when `rounds.py count` says so on a round with no holes: every seated reviewer returned zero, or every finding was dispositioned and none was folded. The second is the fixed point the first was standing in for ── a seat returns zero about the bytes in front of it, so one fold anywhere hands every already-silent seat something new to read, and a clean zero from N seats can only land on a round that folded nothing anyway. A fresh reviewer's first-pass zero is a stronger signal and an owner-paid extra (~one generation of cost); ask before spending it, never substitute it for the same-seat zero. Eleven fresh generations without a round trip (2026-09-02) is the failure this rule closes.
- **Shrinking is part of the loop, not a tidy-up after it.** Every round, the folds go in and nothing comes out unless you take it out: what a later ruling superseded, a check another check now covers, a comment about a check that no longer exists, a defence against a risk closed somewhere else. Do this before dispatching, and say in the audit trail what came out ── a shrink moves the plan exactly as a fold does, so the seats read it and the same convergence counts it. Do not leave it to noticing: fifty-four rounds of this loop folded 420 findings and removed nothing, which is why `rounds.py run` refuses over a phase past the per-phase byte cap.
- A dead seat is a hole, not a clean answer. When a runtime is down (an exhausted balance, an outage), use the substitution seats documents (`--substitute-runtime FROM=TO`) and report the run as a fallback run. A timeout is a hole too ── shrink the brief's scope before re-dispatching, never re-send the same weight to the same runtime.
- A round whose **only** defect is a hole leaves the draft untouched, and the next `rounds.py run` re-dispatches the holed seat while carrying every seat whose zero already stands on this byte-identical draft (`<seat>=carried` in the count line). Do not edit the plan to manufacture a diff, and do not read the carried zeros as a fresh pass: they are the same seats' same answer on the same text, which is exactly what makes re-buying them worthless. The carry is the instrument's, not the session's ── seats does it whenever the plan file has not moved since the previous round's snapshot, because a resumed brief over an empty diff tells a seat not to re-read and a tooled seat that obeys is then failed as "answered without looking", so the hole would repeat forever (measured on the exsource-jev loop, round 25).

Record the trail in a sidecar file beside the plan (`<repo>/_dev/plan/<topic>.audit.md`), never inside the audited plan: one line per round ── the `rounds.py count` line verbatim, what changed, what was refuted and on what evidence ── and the zero that closed the audit. The raw findings and dispositions stay in the rounds ledger (`~/.claude/seats-rounds/<slug>/`), which is the primary source the trail summarises. The owner reads the trail to see what the plan survived; the reviewers read the plan without carrying its history.

## Owner final review

Present the plan and its audit trail, restate what each phase delivers, and wait. The owner may accept, edit, or send a frame-level doubt back to grill. Whether and how the owner read it is theirs to decide ── do not test them for it. Execution is not this skill: when the owner accepts, the plan is the deliverable and this stage is over.
