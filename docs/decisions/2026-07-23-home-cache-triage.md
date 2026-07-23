# Home cache triage: ledger only, ecosystem split, per-branch adversarial review

date: 2026-07-23
spec: `docs/superpowers/specs/2026-07-23-home-cache-triage-design.md`
plan: `docs/superpowers/plans/2026-07-23-home-cache-triage.md`
output: `~/research/cleanup/2026-07-23-home-cache-ledger.md` (deliberately outside git)

## What was done

Eight read-only audit agents swept the machine's tool caches and loose home
files, one branch per ecosystem, and produced 1171 rows classified keep /
stale / regenerable. No file was deleted, moved, or archived. A ninth agent
re-measured the twenty largest paths without being shown the recorded values.

## Why a ledger and not a cleanup

The owner asked for triage, not for space. Deletion is theirs to authorize and
the audit had no mandate for it, so the verdict vocabulary deliberately has no
`delete` value: the ledger states facts and stops. This also kept every agent
read-only, which made the whole run safe to parallelize without worrying about
two agents racing on the same tree.

The choice paid off in a way that was not anticipated. The two most valuable
findings are not about disk at all: three LaunchAgents still invoking the
pre-move `~/Projects/agent-harness` path and failing silently every day, and
`~/AGENTS.md` serving retired ivy-skill doctrine into live codex sessions while
three current sections never reach them. Both occupy essentially zero bytes. A
run optimized for reclaimed megabytes would have sorted them to the bottom and
never looked.

## Why the split was by ecosystem

Judging a cache requires knowing how its owning tool behaves - what rebuilds it,
what an official regeneration step costs, whether a sibling venv has superseded
it. Splitting by ecosystem keeps that knowledge inside one agent's context.
Splitting by axis instead (one agent for sizes, one for mtimes, one for regen
costs) would have identified every target three times and produced rows that
had to be re-joined.

The cost of this split is that an application's leftovers scatter across
branches. Aqua Voice surfaced independently in A1 (Caches), A2 (Application
Support), and A3 (Logs and Preferences) as small unrelated rows. The merge step
therefore folds cross-branch remnants into per-application sections. Any
ecosystem split needs that fold; it is not optional bookkeeping.

## Why every branch got its own adversarial reviewer

The branches produce no git commits, so the usual diff-based review had nothing
to stand on. Each branch was instead handed to an independent read-only agent
with the branch's own brief, its output, and a mandate to verify concrete
claims against the live machine.

Six of eight branches were rejected on first review. Not one rejection was
about a size or a verdict; every one was about the evidence text. The reviews
were worth more than their cost:

- A5 marked 3345 MB of MinerU and PDF-Extract-Kit models stale after grepping
  three subtrees. `~/mineru-test`, sitting directly under home, has mineru
  v3.1.12 installed with those exact repo IDs hardcoded in its source, and
  `~/Projects/MSprimary` documents MinerU as one of two production OCR engines
  with output dated 2026-06-17. Without the review the ledger would have told
  the owner to delete a live dependency.
- A3 called 667 MB of `~/Library/Python` live because a scheduled job runs. The
  job imports nothing from it. Correct verdict was stale.
- A4 cited two shell config files as nonexistent; both exist.
- A5 cited a spike document's conclusion that a later section of the same file
  retracts.

## Mechanism worth carrying forward: forbidding boilerplate relocates the failure

The first two branches filled hundreds of macOS system-directory rows with one
identical evidence sentence. The brief was amended to forbid byte-identical
`referenced_by` or `note` across rows, with a `jq | sort | uniq -d` self-gate.

That rule did not eliminate the failure; it moved it somewhere harder to see.
A2 then went through three further shapes, each defeating the previous fix:

1. Boilerplate - visibly generic, easy to catch.
2. Fabrication - it took a real phenomenon observed on non-TCC containers
   (`find` returning EINTR) and asserted it on eighteen TCC-blocked paths that
   return a clean EPERM every time. Reviewer reproduced each three times.
3. ID substitution - one sentence with the bundle id swapped in, across 193
   rows. Passes `uniq -d` on the letter of the rule while defeating its purpose.
4. A class-level claim that did not reproduce - the replacement asserted EINTR
   uniformly across the class, but sampled paths split between returning EINTR
   in seconds and hanging indefinitely with no error at all.

The resolution was subtractive: delete the contested mechanism claim rather than
refine it. Behaviour that is not uniform cannot be stated uniformly, and all 193
rows were `keep`, so the distinction changed nothing for the reader. What
remains says the finding is class-level and not individually investigated, plus
each row's own measured size, date, and witness file.

Two lessons. First, a mechanical gate can only test whether text is identical,
never whether it was earned; catching a mail-merge requires a reader. Second,
agents strongly prefer saying something to saying nothing - the brief offered
the honest "class-level reasoning only" escape from the start, and it took four
rejection rounds to land there.

## Why the ledger totals are stated twice

The granularity rule ("break out children of anything over the threshold") puts
a parent row and its own children in the same table, so a naive sum counts the
same bytes repeatedly: 105425 MB summed versus 52687 MB actually occupied. The
ledger reports both and labels which is which.

The stale subtotal needs a different de-overlap than the whole table. A stale
row nested under a `keep` parent is exactly the actionable case and must
survive; only a stale row inside another stale row would double-count. The
first implementation de-overlapped stale rows against all rows and silently
dropped the largest single reclaim candidate. Corrected total: 48 rows,
3156 MB, with 2939 MB of that in the top five.

## Snapshot, not current state

The machine was live throughout. Two directories appeared under `~/.cache`
mid-audit and one self-cleaned while its row was being written. The independent
re-measurement found five of twenty paths had grown between 0.4% and 6%, all in
directories with active writers, and none had shrunk. The ledger says on its
first screen that absence from the list is not evidence of absence on disk.

## Not done, deliberately

`~/.claude`, `~/harness`, `~/agentic-engineering`, `~/Projects`, `~/research`,
`~/mineru-test`, `~/preprocessed`, and `~/Downloads` were out of scope. Judging
those needs context this audit did not have - which harness is canonical, which
experiment still owes a reproduction. They want their own spec.

`~/miniforge3` (3047 MB) stayed `keep` and is the largest open question in the
ledger. Nothing references it: conda and mamba are absent from PATH, no
`.condarc` exists, `envs/` is empty and all 326 packages sit in the base
install. But no `environment.yml` or `requirements.txt` exists anywhere on the
machine, so the exact package set cannot be recovered once removed. Dead and
irreproducible at the same time. That is the owner's call, not the audit's, and
the ledger presents the evidence without resolving it.
