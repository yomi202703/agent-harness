---
name: grill-exec
description: Execute an accepted grill plan serially on herdr, one worker per phase with validation receipts; use only inside `HERDR_ENV=1`, not for planning.
---

# grill-exec

The third stage of the line. grill settles the frame, grill-plan writes the
plan, this runs it.

**This build is provisional.** It exists so the line can be driven end to end
before the verification skill is designed, and it says so in its own exit codes:
a run where nothing attacked the result exits 2, never 0. The grill table for
the real executor is paused with a live question on it, and this file is not
that design. Do not read a green run here as a shipped stage.

## What is settled and what is held open

Settled, because grill-plan already fixes it:

- The plan is the input and is read-only. TODO is cut from it; what a finished
  phase taught goes to the decisions ledger, never back into the plan.
- A phase missing any of its six blocks is not executable. `phases.py` names
  which block is missing rather than dispatching a worker at a hole.
- Validation is a command, not a sentence. A Validation block carrying no
  runnable command makes its phase unexecutable.

Held open, and the reason each one is:

- **The verification stage.** `run.py --verify` names the skill that attacks the
  finished tree. The provisional default is `none`, which records
  `verification: not wired` and exits 2. This is the slot the violation
  detection skill takes: when it exists, `--verify <that skill>` replaces the
  placeholder and the exit-2 branch becomes a real verdict.
- **The worktree.** `--cwd` is passed in, checked for being a git work tree,
  and handed to the worker's tab -- it used to be checked and then dropped, so
  `spawn.py` fell back to `os.getcwd()` and isolation held only while the
  driving session happened to be standing in the same tree. In this repository
  a writing run belongs in a farm lane
  (`harness/farm/open_lane.py`) and integration goes through
  `harness/farm/integrate.sh`, never a hand merge. The real stage should open
  and close that lane itself; this build does not.
- **Retry and re-brief.** A worker that goes `protocol_violation` is reported,
  not re-prompted. herdr-ops calls that a judgment call; a provisional build
  does not get to make it silently.

## Invariants

- Serial, one worker per phase. Phase N+1 consumes what phase N produced, which
  the plan states in each phase's Interfaces block; dispatching them together
  means briefing a worker against names that do not exist yet.
- The worker sees its own phase and the frame, never the other phases and never
  the rejected-alternatives section. grill-plan built the Interfaces block
  precisely so a worker that sees only its own phase still knows its
  neighbours' shapes.
- The worker's report is not the verdict. After a report lands, this session
  runs the phase's Validation command itself through `harness/verify/run.sh` and
  keeps the receipt, which names the argv, the exit and the tree it certifies.
- Fail-closed. A phase whose Validation could not be run is `unevaluated`, never
  `passed`. Exit codes are three-valued: 0 pass, 1 fail, 2 could not evaluate.
- The run stops at the first phase that does not pass, because a later phase
  consumes an interface the failed one owed.
- Workers do not commit. A grok worker's argv denies `Bash(git commit *)` and
  `Bash(git push *)`. A codex worker's argv is codex-ops', and `codex-ops`
  says what, if anything, stops it; count on the brief, the phase check and
  your review. Nothing
  here reconciles commits either way: take them yourself after reading what
  the worker left in the tree.
- `HERDR_ENV=1` or stop. Every refusal is exit 2 with the reason named.

## Running it

```bash
S=~/.claude/skills/grill-exec/scripts

python3 $S/run.py plan --plan <repo>/_dev/plan/<topic>.md
python3 $S/run.py run  --plan <repo>/_dev/plan/<topic>.md \
                       --cwd <worktree> --run-dir <dir>
python3 $S/run.py status --run-dir <dir>
```

`run` takes `--kind grok|codex` (default grok), `--model` (the worker's model id; required for grok, omitted for codex so the worker lands on codex-ops' pin), `--start N` and `--only N` to
re-run part of a plan, `--timeout-ms` to bound a single wait, and `--verify` for
the substitution point above. Everything it writes lands under `--run-dir`: one
brief, one report, one ledger and one receipt directory per phase, plus
`state.json`, rewritten after every phase so an interrupted run is readable.
Workers write their reports there, so keep `--run-dir` inside the work tree
(`--cwd`) when a worker runs under a filesystem sandbox: a report it cannot
write reads as `protocol_violation`, not as a refused path. `run` warns on
stderr when the directory is outside `--cwd`, which the default under
`$TMPDIR` always is.

`phases.py` and `brief.py` are usable on their own and change nothing:

```bash
python3 $S/phases.py check <plan>
python3 $S/phases.py show  <plan> 2
python3 $S/brief.py render --plan <plan> --phase 2 \
        --report /abs/report.md --cwd <worktree>
```

## What the scripts refuse

| script | exit 0 means | exit 1 | exit 2 |
|---|---|---|---|
| `phases.py` | every phase carries its six blocks and a runnable Validation command | a phase does not | the plan could not be read at all: absent, empty, no phase heading, duplicate phase number, unclosed code fence |
| `brief.py` | the brief rendered for an executable phase | the phase is not executable; the brief still printed | unreadable plan, unknown phase number, a `--report` that is not absolute |
| `run.py` | every phase passed and verification passed | a phase's Validation failed, or the plan is not executable as written | not in a herdr pane, `--cwd` is not a git work tree, a herdr-ops script errored, or verification is not wired |

A relative `--report` is refused because herdr-ops measured the failure it
causes: a `$TMPDIR` the worker's shell expands differently yields a worker that
finishes its turn and writes nothing, which reads as `protocol_violation` and
costs a whole phase to diagnose.

## What is judgment, not script

- Whether the plan is ready at all. `run.py plan` grades its shape; it cannot
  tell you the plan is wrong, only that it is incomplete.
- Which worktree. A writing run in this repository belongs in a farm lane with
  a contract, and the lane is opened and integrated by hand until the real
  stage owns it.
- Whether a `protocol_violation` worker gets one re-brief or is cleaned up.
- When a run that exits 2 for verification not wired is acceptable. Until the
  violation detection skill lands, that is every run, and the answer is that the
  tree is unverified and should be treated that way.

## Read next

- `~/.claude/skills/grill-plan/SKILL.md`: what the plan promises, which is what
  this stage is entitled to assume.
- `~/.claude/skills/herdr-ops/SKILL.md` and its `reference/recipes.md`: the
  spawn, deliver, wait and cleanup contract, the error codes, and the worker
  brief template this skill's briefs are built to.
- `~/harness/agent-harness/harness/farm/`: `open_lane.py` cuts the worktree a
  writing run belongs in, and `integrate.py` is the only merge path.
