# failures design (2026-10-05)

A fourth governance role beside the ledger, the queue and the always-loaded layer: one record per premise that reality contradicted. Each repository keeps its own records; leak-check collects them on the owner's word, passes them through its scanner, and holds the review whose output is a check that turns red on the failure, so the same mistake cannot be made twice, not a fix in the repository it came from. Settled with the owner in conversation on 2026-10-05, without a grill ledger.

## Why

- Failures are the asset a human should be reading, and nothing collects them. They are spread over decision units (603 in this repo; `unknown-then` and `retrigger` were designed as the projection to a failure catalogue, governance-decisions.md line 7, and nothing projects them), TODO rows (seats writing outside its sandbox, grok's sweep deleting frozen WCAG floors, the verifier nobody verifies), herdr-ops contract sightings, and remeasure.py output. Five other repositories hold their own ledgers (MSprimary 144 units, TDF 19, trawl 4, xlsx-jsf 2, ivy 1) and none shares a reader with this one.
- An agent that finds a failure today fixes it where it stands and moves on. The fix is repo-specific; the way the premise was wrong is not, and that is what gets lost.
- The owner's words: 「失敗こそが最大の資産でありそれこそ人間が見るべきもの」. The hub's output is 資産化 only; applying it to the repository the failure came from is not the hub's job. The asset has a definite form: 「それ自体を検証スクリプトに落とす。今後２度と同じミスをしないような頑健なスクリプトを構築したい」. A failure becomes a check. Where no command can decide it (「スクリプト化が無理なものは基本的にない」, but when it happens), the answer is a line in the global policy or a change to the environment, never prose a reader applies. This is the standing rule for authoring any rule (CLAUDE.md, Authoring a rule): script or prose, and prose only with the reason scripting failed.

## Owner rulings (2026-10-05)

- A failure is a standing entity beside decisions and TODO, not a decision and not a queue row. Independence of the two moments: an agent files at the moment it notices, cheaply, with no analysis; analysis happens later, in bulk, when the owner says 「回収」.
- Records live in the repository where the failure happened, `docs/failures/`, not in a central place. Filing needs no skill: the agent writes one file in its own tree. The crossing of a repository boundary happens once, at collection, and leak-check owns that crossing because it already decides what may leave a tree (fingerprints only, the denylist).
- The unit of record is one observed contradiction of one premise (前提), not a fix and not an incident. A fix is a diff and belongs to its repository; a premise that turned out false travels. The same premise failing twice is two records (recurrence is the evidence), and one incident that falsifies three premises is three. Design work is not excluded: a design change counts when a premise the agent was relying on was contradicted (a measured floor deleted) and does not when no premise stood (a preference moved). The premise need not have been written anywhere; the filing invariant is that there was a claim the agent was relying on just before the observation, and the observation was counterevidence to it. The one question before filing: can that claim be said in one sentence? If not, nothing is filed.
- Relation to decisions is a field, not a new relation type. A failure names the unit whose `unknown-then` or `retrigger` it realised, when there is one; the check unit written after review names the failure ids in its `basis=`.
- seats is a later source, not a dependency. Its findings are predictions; failures are what happened. A `predicted-by` field connects them once records exist to measure against. seats is not changed until about twenty failures show how many it had predicted. seats' own backlog of improvements, which the owner says is long and reaches past its skill structure, is a separate TODO row (2026-10-05).
- The review's output is a check, not a lesson (owner, 2026-10-05, on ChatGPT's proposal of lessons as optional governance decisions: 「教訓でなくそれ自体を検証スクリプトに落とす」). A decision unit records the check's adoption and names it in `confirmation`; the unit is the receipt, the script is the asset.
- Field names: `premise`, `source`, `broke` (English); 前提が崩れた in conversation.

## The record

One markdown file per failure under `<repo>/docs/failures/`, named `{id}.md`, append-only like a decision unit. The id is `f-<ns>-YYYYMMDD-HHMMSS` with the namespace read off the repository's decision ids (`f-ah-` here, `f-ms-` in MSprimary), allocated from the clock and created with `O_EXCL`, so concurrent sessions never overwrite each other (the `new_decision.py` rule).

```markdown
# f-ah-20261005-101500

- id: f-ah-20261005-101500
- premise: `codex exec resume` runs in the cwd the session was opened in, so a resume needs no cwd of its own.
- source: skills/codex-ops/reference/codex-manual.md §10 (from help text, never measured)
- broke: remeasure.py 2026-10-03: a resume launched from skills/codex-ops/scripts/ wrote ok.txt there; the rollout's turn_context.cwd was that directory.
- decision: d-ah-20260930-134221
- provenance: date=2026-10-03; actor=claude-opus-5-5; model=claude-opus-5-5; kind=measurement
```

- `premise` is the claim that was being relied on, in one sentence. The filing test lives here: a record whose premise cannot be stated is refused. A premise manufactured after the fact ("the system handles X correctly") is the form's known weakness; the validator cannot see it, the review session can, and sends it back (below).
- `source` is where the premise was written, when the filer knows: a file and section, a test name, a plan line, a decision id. `UNKNOWN` means not identified at filing, and nothing more. Establishing that a premise was written nowhere takes a search, and the filer does no searching. The path is read at the `git=` revision in provenance, since a path and section are mutable.
- `broke` is how the contradiction was observed: a command, a measurement, a user report. Not the fix, not the cause.
- `decision` has three states: a unit id when the filer knows it, `UNKNOWN` when not checked, `NONE` only when absence was actually established, which is the review session's finding, not the filer's.
- `provenance` as in a decision unit, `date=`, `actor=`, `model=` required, `kind=` free, plus what the filing tool captures by itself: `observed=` (when reality contradicted the premise, which is not the filing time the id carries), `git=` (the revision and, when in one, the worktree), and `run=` (an optional locator for the run, test or session the observation came from; several records from one run share it, so the analysis does not count one incident four times).
- Not in the record: cause, fix, severity, owner. Cause and fix are the analysis's output. Severity is a judgement the review makes with the owner, not the filer alone.

What is required of the filer is the premise and the contradiction. Everything mechanical in provenance is captured by the tool; `source` and `decision` may stay UNKNOWN. No fixing, no root cause, no reading of other repositories, no skill. An agent that has just found and fixed something is tempted either to skip filing or to invent a tidy premise; a form that demands nothing it would have to look up removes the first temptation, and the review catches the second.

## Where it sits in governance

- The role table in `harness/global/CLAUDE.md` gains a fourth row: what went wrong | `docs/failures/` | read at collection, and by the owner when a check goes red and the shape it came from is wanted | written when a written premise is contradicted | one record per broken premise. The file is 5,163 bytes against a 32,768 cap; one row and one `- Read` pointer fit.
- `harness/global/reference/governance-failures.md` is the conditional-read reference: the filing test, the fields, what the collector does, the review's three outputs. Read when about to file, and when collecting.
- The drawn repository shape gains `docs/failures/` under `docs/`. `check_repo_shape.py` does not require it in every tree, for the same reason it requires neither the queue nor the ledger (its docstring); when the directory exists, every file in it validates.
- `scripts/check_failure_records.py` is the validator, on the pattern of `check_decision_records.py`: fixed field list, id pattern, provenance keys, refusal of a staged change to a committed record, `--root` for any tree. It joins `scripts/check.py`'s route here and docops' role checks for the fleet.
- `scripts/new_decision.py` gains the kind `failure`: same clock id and `O_EXCL`, prefix inferred from the ledger beside it, body on stdin.

## Collection: leak-check `collect`

The only step that reads another repository. Run by the owner's word, in a session on agent-harness.

1. Enumerate the fleet. The repository list is the one docops' `sweep_fleet.py --repos` takes; `collect` takes the same argument. agent-harness may be in the list: its own records are filed in place, and collecting them runs the same scan and gives the review one log to read.
2. For each repository, list every committed `docs/failures/*.md` and subtract the (repository, id, content hash) triples the hub already holds. Set reconciliation, never a clock watermark: an older id can arrive later through a merge, a cherry-pick, a restored repository or a newly added fleet member, and a watermark would skip it silently, which is the one failure this system must not have. Seven repositories and thousands of records are still a trivial set difference. Only committed records are read, so what is scanned is what is copied.
3. Run `leak_scan.sh --files-from` over those files with the repository's own denylist, and scan the exact bytes that will be appended to the hub, not only the origin file: the hub stores the parsed fields serialised as JSON, which are not the same bytes as the markdown. A record that trips SECRET, EMAIL or DATA is withheld: the hub gets its id, repository and the detector's fingerprint, never the text, and the report ends with a `NEXT:` naming the file and saying a withheld record is still cited by id in any lesson.
4. Append one event per record to `docs/failures/collected.jsonl` in agent-harness. An event carries the repository, the id, the state (`collected`, `withheld`, `reviewed`, `rejected`), `at`, the origin file's sha256, the scanner's revision and the denylist's hash under which it passed, and for `collected` the five fields. Append-only; `check_failure_records.py` validates it too. A scanner pass is not permanent clearance: when the scanner or a denylist changes, `collect --rescan` re-runs withheld and collected records under the new policy and appends the new verdict.
5. Print the collection report: counts per repository and state, the withheld ids, and the records whose `source` or `decision` is UNKNOWN, which are where the review starts.

`collect` writes nothing into any repository it reads. The hub's copy is a snapshot with a definite boundary-crossing history, not a second authority: the origin's committed file is the record, and the hub holds what crossed and under which rules.

## Review: a failure becomes a check

Read the uncollected-by-review events in `collected.jsonl`, with the owner, or with ChatGPT through chatgpt-app's client when the owner asks for a second reader. Each record gets a `reviewed` event, or a `rejected` one when it is not a failure (a fix written in epistemic language, a preference change, a single timeout filed against a statement about the usual case). The questions, in order: which failures share a premise shape; for each shape, what one command would have gone red at the time; where else in the fleet the same shape stands today.

The output for a reviewed shape is one of three things, and the first is the default:

1. A check. A script that goes red on the failure as it happened and green once the premise holds again. It enters only after it has been seen red on the historical case (the rule the grill-run row already cites from prisma-harness: a rule enters only if it turns red on its historical case). Where it lives follows from what it reads: a check about an arbitrary repository's tree takes `--root` and sits in `agent-harness/scripts/` beside `check_repo_shape.py`, run over the fleet by docops' sweep; a check about this repository joins `scripts/check.py`'s route; a check about a tool's behaviour joins that skill's admission suite (`remeasure.py` for codex). The resume cwd failure became `remeasure.py`'s "resume: runs in the process cwd" check on 2026-10-03, before this design existed; that is the shape every review aims at.
2. A line in the global policy. When no command decides it, `harness/global/CLAUDE.md` (always loaded in every repository) gains the rule, within its caps, and the unit says why no script could hold it. This is the owner's second answer: 「global md の方針を切り替える」.
3. A change to the environment. A hook, a sandbox setting, a denylist entry, a pinned version: something that makes the mistake impossible to make rather than detected after. Recorded the same way.

Each adoption is a decision unit in agent-harness, `kind=check`, whose `confirmation` is the command that runs the check (or UNKNOWN with the reason, for a policy line), `basis=` the failure ids, `retrigger` the shape's next appearance. The unit is the receipt; the script is the asset. A review that finds no shape worth a check produces `reviewed` events and no unit: nothing is written for the sake of writing.

The `reviewed` event names what the failure became: `check=scripts/check_x.py`, `policy=d-ah-…`, `env=d-ah-…`, or `open` when the review saw the shape but has not built the check yet. The digest counts the `open` ones, which is the hub's own queue.

Nothing the review produces is applied to the origin repository by the hub. A fleet check with `--root` will go red there when docops sweeps it, and that red is the origin's own session's to answer; if the owner wants a fix there, it is a TODO row in that repository, written by its own session.

## Later: seats as a source

Not in this plan. seats' findings are predictions and failures are observations; linking them (a `predicted-by` field, a search of seats run directories for a refuted finding that matches) is worth doing once about twenty records exist and show how many failures seats had predicted. Building the matching now would be the kind of premature structure this system exists to expose, and the right linkage may look different once the records are there. seats' run directories keep findings and dispositions as JSON, so nothing is lost by waiting.

## Phases

Each phase ends when its validation command passes; nothing in a later phase starts before.

Status 2026-10-05: the tooling of all three phases was built in one pass on the owner's word (「etoeでお願いします」): `check_failure_records.py`, `new_decision.py failure`, the CLAUDE.md row and pointer, `governance-failures.md`, `collect.py` with `collect`, `review`, `reject`, `digest` and `gate`, the scratch-fleet test, and leak-check's SKILL.md in English. Phase 1's record gate is open (n=4 records, one repository) and is a queue row whose needle is `collect.py gate`. One finding against the plan: the `--rescan` exemption route it named for a withheld EMAIL does not exist, because the scanner's exemptions (`denyexempt`) are for denylist words; a withheld record is answered by a new record with the value redacted, and the test exercises `--rescan` through a denylist change instead. A second finding came from the first real run: the hub log committed after `collect` failed `leak_scan.sh` on every line, because `scan()` had serialised only the five fields while the `repo` key carried the absolute home path (f-ah-20261005-015947). The collector now scans the whole event line it appends and names the repository by the scanner's own rule, home folded to `~` (d-ah-20261005-020156); step 3 above is true of the code only since that unit.

1. The record. `new_decision.py failure` (captures `observed=`, `git=`, `run=`), `check_failure_records.py`, the shape line, the CLAUDE.md row and `governance-failures.md`; the resume cwd failure above filed in this repository. The phase does not end on one record: one record validates syntax, not the form. It ends when 10 to 20 records have been filed by hand across at least three repositories and the form has been revised against them. Validation: `python3 scripts/check.py` exits 0 with the validator in its route, and `ls ~/Projects/*/docs/failures/*.md ~/harness/agent-harness/docs/failures/*.md` counts at least 10 across 3 repositories.
2. Collection. `leak-check/scripts/collect.py` with set reconciliation, content hashes, scanner-policy identity, the four states and `--rescan`; the report with `NEXT:`. Validation: a run over a scratch fleet of two repositories, one holding a record with a planted email, ends with one `collected` and one `withheld` event, the origin repositories unchanged (`git status --porcelain` empty in both), a second run appends nothing, and a run after adding the planted address's domain to the denylist exemption plus `--rescan` appends one `collected` event for the withheld id.
3. Review. `governance-failures.md`'s review section, the `reviewed` and `rejected` events, a digest view (`collect.py digest`, markdown, pending records by repository and what each reviewed one became) for the owner, and one real review session that turns at least one shape into a check. Validation: every `collected` event in the batch has a `reviewed` or `rejected` event; at least one check exists that is red on a fixture of its historical failure and green on the fixed state, is on a route (`check.py`, a docops sweep or an admission suite), and is named by a unit with `kind=check`.

leak-check's SKILL.md is rewritten in English in phase 2, under the sweep rule already on the queue: the scanner's facts stay in `leak_scan.sh` and its tests, and the SKILL.md holds what an agent chooses (scan or collect, which fleet, when to call it) and the `NEXT:` rule.

## Not doing

- No automatic filing from hooks or sweeps in phases 1 to 3. Filing starts by hand, so the form is shaped by real records before anything generates them.
- No clock watermark anywhere. Ids are labels for humans; collection state is a set of (repository, id, hash).
- No seats link in this plan (see above).
- No new relation type. The failure's `decision` field and the check unit's `basis=` are the two directions.
- No central write at filing time. An agent in repository X never commits in agent-harness.
- No severity field. Severity is what the owner and the collector judge when reading.
- No prose lessons. A shape the review cannot script yet is an `open` event, not a paragraph an agent is expected to remember.

## Review of 2026-10-05 (ChatGPT, through chatgpt-app)

Sent the first draft with five questions. Adopted into the text above, with one change by the owner: the review's output is a check that turns red on the failure, not a lesson (ChatGPT proposed lessons as optional governance decisions; the owner ruled that every failure is to be scripted, with a policy line or an environment change as the fallback when it cannot be). The rest: the unit is one observed contradiction (recurrence stays visible); the premise need not have been written (the draft contradicted itself on this); `source: UNKNOWN` and `decision: UNKNOWN` mean not identified at filing, with `NONE` reserved for an established absence; `observed=`, `git=` and `run=` captured by the tool; `source` bound to the `git=` revision; the clock watermark replaced by set reconciliation on (repository, id, hash); the scanner run on the exact bytes appended, with the scanner's revision and the denylist's hash recorded and `--rescan` for a changed policy; only committed records are collected (closes the scan-then-reread gap); states as append-only events; a review writes nothing for its own sake, and a unit only when a check, a policy line or an environment change is adopted; phase 1 ends on 10 to 20 hand-filed records, not one; the seats phase dropped. Its two predictions of what breaks first: filing quality (an agent inventing a neat premise after the fix, or skipping filing because it thinks it must look up `source` and `decision`), which the form now asks nothing it would have to look up for; and the clock watermark, now gone.

Still open:

- Known weaknesses of the unit the validator cannot see: compound premises (A and B together imply C, neither false alone), probabilistic ones (one timeout against "usually under 10 s"), and omission (no one modelled the dimension at all). The review catches these; the digest should count how many records were `rejected` for each, since a high count is a reason to change the form.
- The fleet list is a comma-separated argument today; a file under agent-harness naming the fleet would serve both docops and collect.
