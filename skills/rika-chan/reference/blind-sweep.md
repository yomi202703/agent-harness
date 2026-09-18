# blind-sweep pass (parallel read-only observation)

節: Contract / Before init / Procedure / Lane dispatch / Adjudication / Primitive behaviour / Non-verdict closes / Bootstrap / Serial fallback

Default on every broad run (owner may skip it explicitly); on a narrow run only when the owner names `blind sweep` or `cleanup-audit`. The run's job is a verdict, not partial evidence: the whole cycle (init → catalog → lanes → synthesize → close → finalize) reaches a `finalize` verdict BEFORE C0 and any mutation pass, and main edits nothing under the target in between (the snapshot guard makes any such edit a dead run). Main is the only controller; lanes are read-only researchers. A cycle that cannot reach a verdict blocks the run ── see below.

## Contract (owned by the primitives, not this doc)
`scripts/blind_sweep.py` is a thin CLI over `evidence_state` / `observation_dag` / `class_closure`. Every refusal comes from the primitives; do not work around one ── a refusal is a finding about the run. State lives outside the target and outside any repository: pass an absolute root under `~/.local/state/agent-harness/blind-sweep/`. A relative root resolves to wherever the caller stands, so the primitive refuses any root with a repository above it.

## Before init
Probe for another writer: `python3 scripts/parallel_probe.py <target>`. Exit 1 means one is visible and the owner decides whether to skip; exit 2 means a signal could not be collected, which is not the same as quiet. Read the note the probe prints: a tree that looks still can acquire a writer after the probe runs, and a session working without committing is invisible to the commit log by construction. The real protection is cheap recovery, not the probe.

Recover this way when the target moves mid-run. Re-init under a fresh run id. Compare the two runs' `snapshot.entries` entry by entry rather than comparing manifest hashes, which answer only all-or-nothing. Intersect the moved paths with each lane's `claimed_files` and with the catalog entries' cited paths. Re-dispatch only the lanes whose claimed files actually moved; a lane whose every claimed file is byte-identical across both snapshots can be recorded again unchanged, because the same content cannot hold different evidence. The catalog hash is computed from entries, so inventory that merely grew needs no re-binding.

Run ids are disposable. A retry takes a new suffix (`<repo>-YYYYMMDDb`), never the id that already has state.

Resolve the target and the state root in one response and type `init` in the next. Calls issued together in a single response have an order but no information flow between them, so a resolution made in the same batch as the init does not reach the init's arguments.

The sweep goes before C0 or it means nothing: it would observe the tree as main has already corrected it, and the run's own repairs would be invisible to its own evidence. This cannot be recovered by running it later. On noticing it was skipped, return an ordering violation rather than partial evidence, and restart from the top of the next run.

## Procedure
1. Init: `blind_sweep.py init <root> <run-id> <target>`. The target is the run's observation center: the handed subtree, or the worktree root when the handed path is the repository root. The search radius (the owning repository) is where later passes grep, while the target stays the center. The snapshot freezes tracked and untracked files; a snapshot failure means the tree is being written ── stop and say so. Between init and the run's end, main edits nothing under the target ── not even this skill's own docs; the snapshot guard turns that edit into a dead run.
2. Stale catalog first: dispatch one read-only researcher (sonnet, typed `researcher`) over the full inventory to list stale references ── paths, ids, imports, links that point at things that do not exist. It writes `entries.json`; main derives the axis plan from the repo skeleton (group files into 2-4 lanes; every remaining file either lane-assigned or skipped with a reason) and records `catalog entries.json plan.json`. The primitive computes the four-way disclosure; a file you forgot is `unassigned` and will block synthesis ── fix the plan, not the contract.
3. Lanes: dispatch one researcher per lane in parallel (sonnet; read-only; no Agent tool), with the prompt the generator renders (below). Record each with `report`. A refused report goes back to its own lane to renormalize; main never edits lane evidence.
4. Adjudicate in main: reopen the cited files yourself ── researcher summaries are candidates, not evidence. Then record `synthesize classes.json`: every occurrence into exactly one promoted or dismissed class, every implicated entry routed once. A refused synthesis (or an `unassigned`/`failed` file that blocks it) does NOT end the run as an acceptable partial: it is a non-verdict close and blocks the run (see below), unless the owner explicitly skipped blind-sweep.
5. Close what can close: for a promoted class whose defect is already absent (or that main fixed after this run in the normal passes ── then it closes in the next run, not this one), run its full-inventory `zero-check`; failures raise and persist nothing. No promoted classes → `vacuous-check`. Then `close resolutions.json`: fixed needs its passing check; present/preserve stay open with a reason.
6. Verdict: `finalize` is the only producer of the global verdict and the run's completion condition (reaching it is the pass). It refuses while classes are open or the target moved ── it verifies against the frozen snapshot, so any target edit between init and finalize forfeits the verdict. On a target changed since a prior run, `recheck prior_paths.json` first: prior dismissals must be re-covered.
7. Return surface: coverage (included / skipped / failed / unassigned), findings and classes with statuses, lane failures, zero-check results, open classes, and the global verdict or the named reason there is none. Local words only below finalization; the primitives reject the word clean anywhere else.

## Lane dispatch
Render the prompt, do not compose it: `python3 scripts/lane_prompt.py <root> <run-id> <lane>`. It derives from the recorded run everything a hand-written prompt gets wrong ── the exact assignment, the output schema by key name, the bound catalog hash placed outside the example object as a value to copy, the reserved-word rule with its word-boundary behaviour, and the read-only constraints it detects on this particular target. Its docstring carries why each clause is there.

It exits 1 when the rendered prompt passes the `clean-fork` spawn limit, which the hook enforces at PreToolUse before any model call. That is a statement about the assignment, not the prompt: split the lane rather than trimming the contract.

What the generator cannot supply is the axis plan. Two decisions stay with main:

- Extension skips belong in the plan, not in the lane. `record_synthesis` refuses unconditionally while any `failed_files` remain, so a lane that honestly reports a spreadsheet as unreadable stops the run with every observation already in hand. Assign only what can be read, and give binary formats a skip reason at plan time. Telling a lane to report what it cannot read is right for the unexpected kind of unreadable, not a licence to hand it the known kind.
- Prefix skips for directories the snapshot walker does not exclude (below).

## Adjudication
Adjudicate before recording. `report:<lane>` is append-only once written, so a finding added to that lane afterwards cannot enter the same run and the run has to be rebuilt. The zero-finding report is the one most tempting to record immediately and the one most likely to be incomplete.

Zero findings is not evidence of health. A catalog researcher looks only for references that fail to resolve, so a reference that resolves and lies is structurally invisible to it, and the same document set can yield a full slate of findings from a later lane. Read a zero count as "this axis saw nothing", never as "the subject is sound". The same holds for a file main wrote and then had observed: main's own zero is the weakest evidence in the run.

Run the mechanical detectors before recording a lane's report rather than after. A detector run afterwards adds occurrences to a class that is already promoted, which costs a round trip to merge; run it first and the lane's reading and the detector's enumeration land in one class. Lanes read and detectors enumerate, so a detector finding more occurrences of a class a lane already raised is the expected division of labour, not a new class.

Repair the class, not the citation. A promoted class says a mechanism is broken and the lane's occurrences are samples of it. Decide how every occurrence of the class would be enumerated before fixing any one of them, and if that enumeration is not a single grep, replace the mechanism instead of the instances. Before writing that a class is fixed, grep the identifier the fix introduced and confirm a test exists that the claim could turn red; a repair no test can contradict is a claim, not a repair.

A finding an observation pass produced gets routed into this run's ledger, always. Something main dismissed earlier in the same run that comes back from an observation path is reconciled against that dismissal rather than filed as new.

When a lane pushes back that a claim in a doc appears nowhere in the repository, check whether its assignment was a module rather than the root. A pushback that looked only at the root is correct about the wrong scope.

## Primitive behaviour worth knowing before arguing with a refusal
- `record_closure` takes `{class_id: {"resolution", "reason"}}`. A list raises an unhashable-type TypeError; a bare string value raises on `.get`. `record_report`'s `stale_assessments` values are objects for the same reason and fail the same way.
- A run whose promoted classes all close as present or preserve still finalizes. The verdict is `clean: false` with an `open` map naming each class and its resolution, and that map is the verdict. `record_vacuous_zero_check` is what refuses while promoted classes exist; `record_closure` demands a passing zero-check only for `fixed`.
- `reject_clean` scans authored fields by position, not by value, so a real file whose path carries the word passes and an authored verdict does not. `class_id` is an authored value, so a word-boundary `clean` inside one is refused at synthesis.
- The snapshot walker excludes a path element named exactly `.git`. A sibling rescue directory such as `.git.broken`, a virtual environment, and any cache a lane leaves behind all enter the snapshot. Give them prefix skips at plan time.
- Paths a lane supplies pass through a normalization transport layer before comparison, so a lane reporting the decomposed spelling of a name the repository holds composed is accepted and recorded under the inventory's spelling. Evidence text is never transported.
- A killed Workflow's completed agents keep their return values in `~/.claude/projects/<proj>/<session>/subagents/workflows/<runId>/journal.jsonl`. The journal holds agents by id only, so read each `agent-<id>.jsonl`'s first user prompt to match them up; putting a slug in the prompt makes that cheap. `resumeFromRunId` is same-session only, so recovery across sessions means fixing the recovered data to a file and having an agent read that file.

## The run completes only at a verdict
Not DONE until `finalize` returns a verdict. Four non-verdict closes, all blocking the run as must-fix (sole exemption: an explicit owner skip):

1. catalog refused by a primitive.
2. synthesis refused.
3. an `unassigned`/`failed` file that blocks synthesis.
4. the target changed before `finalize` (it demands a `recheck`).

Blocking, not continuing, is the point: a class that closed partial once recurs, so a blocked run returns the blocker as headline and stops there ── it does not slide into C0 and the mutation passes on unobserved ground.

A tree that still holds the defect cannot produce a verdict, because present and preserve are open: `blocked(bootstrap)` into C0, and the verdict comes from the next run. That is the normal path, not a failure.

## Bootstrap exception
When the only way to clear a blocker is to edit the target (a primitive fix like `reject_clean`, a file a lane needs), editing forfeits this run's `finalize` ── a verdict this run is impossible by construction. That one case is normal: fix it, and the next run (clean, before any edit) reaches the verdict. Return `blocked(bootstrap): <blocker> ── fixed/to fix, verdict next run`. The gate fired and forced the fix; do not dress it as a clean.

What survives a forfeited verdict is the observation. Lane reports and synthesis stay in run state, so the next run repairs the blocker and goes for the verdict rather than re-observing ground already covered.

## Serial fallback
No parallelism available ── run the same lanes serially in main with the same file contracts. The evidence shape does not change; only the wall clock does.
