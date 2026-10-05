# rika-chan as a script — design

Status: Phase A accepted by the owner on 2026-10-05 (「OK」 after the consultation summary). Decision: d-ah-20261005-015057 removed the repo-tidying passes first, so this design covers only what is left.

## Goal

The owner's words: 「これを完全にスクリプトに落とそうと思っている」. Read "completely scripted" as: no agent decides what happens next. A Python orchestrator owns ordering, gates, commits, verification, run state, resume and the DONE block. Judgment (3a/3b/3c, skill-shape reading rules, the disposition of findings) enters only through typed ports: a JSON request goes out, and a JSON answer comes back and is validated.

A port is filled today by the in-session agent, which follows the pass's reference doc. A later phase replaces individual ports with LLM functions (`claude -p` / codex client with a schema), with no change to the orchestrator.

## Phases

- A (this design): deterministic skeleton over the existing primitives. Every judgment step is a port the agent fills. Value: the procedure can no longer reorder itself, skip a gate, or forget the baseline.
- B (done 2026-10-05, see "Phase B" below): each cleanup pass gets a candidate generator, and the request carries candidates. `unobserved` is derived from coverage, not reported by the agent. A hook preflight runs before any work.
- C: ports become LLM functions in this order: 3a, then 3c, skill-shape, disposition, and 3b last. Edits come back as patches made in a disposable worktree. A validator checks paths, base blobs and scope, then runs `git apply`.
- D: proposal-only runs against repos already cleaned by hand, to measure disagreement before any auto-apply.

## Phase A shape

One file, `skills/rika-chan/scripts/rika.py`, stdlib only, with tests in `skills/rika-chan/scripts/tests/`. Existing machinery is wrapped, never ported: `scripts/blind_sweep.py`, `scripts/parallel_probe.py`, `scripts/evidence_state.snapshot`, `skills/leak-check/leak_scan.sh`, `reference/shape_gate.py`, `reference/detect.sh`.

```
rika.py start <path> [--only P,..] [--disable P,..] [--skip-blind-sweep REASON]
                     [--verify-cmd CMD] [--trailer LINE]...
rika.py next <run-id>                  advance until DONE, BLOCKED or a port
rika.py submit <run-id> <port> <answer.json>
rika.py report <run-id>                print the DONE block
```

Exit codes: 0 DONE, 1 BLOCKED, 3 awaiting a port (the request is printed as JSON), 2 usage or internal error.

Run state lives at `~/.local/state/agent-harness/rika-chan/<run-id>/state.json`, outside every repository, the same rule blind-sweep follows. Writes are atomic: a temp file followed by `os.replace`. Every commit carries the trailers `Rika-Run: <id>` and `Rika-Phase: C0|close`. A commit interrupted before the state was saved is recovered by reading HEAD's trailers.

## Steps and gates

| step | kind | rule |
| --- | --- | --- |
| resolve | auto | realpath, then `rev-parse --show-toplevel`. Failure: BLOCKED. The center is the target; the radius is the repo. |
| leak audit | auto | `leak_scan.sh --tracked`. Exit 1 or 2: BLOCKED (a committed leak goes to the owner). |
| hook preflight | auto | Phase B. The repository's pre-commit hook (`git hook run`, global `core.hooksPath` included) runs once against a throwaway index holding the C0 set. Red: BLOCKED `HOOK_PREFLIGHT` before blind-sweep, C0 or any edit. |
| concurrency | auto + port | `parallel_probe.py`. Exit 0: continue. Exit 1: port `concurrency` (owner answers proceed or stop). Exit 2: BLOCKED, because an unmeasured safety property is not exclusivity. |
| blind-sweep | auto + port | Init by the orchestrator. The port `blind_sweep` hands root/run-id to the agent, which drives catalog→finalize with the existing CLI. Accepted answers: `verdict` (the orchestrator reads `final` from the blind-sweep run.json and re-snapshots the target), `bootstrap` (blocker named), `blocked` (the run is BLOCKED). An owner skip given at start is DISABLED. |
| C0 | auto | Gate: blind-sweep is verdict, bootstrap or owner skip. A dirty tree is committed after `leak_scan.sh --staged`; a clean tree takes HEAD as the seed. |
| baseline | auto | When cleanup will run and a verify command exists, run it once at C0 and keep its failing ids. |
| 3a → 3b → 3c | port each | Gate: C0 exists. The answer carries status (RAN/CLEAN/UNKNOWN), unobserved, its detail, a summary and removed identifiers. If 3c answers `reintroduced_inconsistency: true`, 3a runs once more. |
| skill-shape | auto + port | Applies when the run's scope (dirty at start, plus everything changed since the start head) holds a SKILL.md or a `reference/*.md`. The request carries `shape_gate.py` and `detect.sh` output. Otherwise SKIPPED. |
| verify | auto | Required when the diff since C0 holds a D or R entry, any change to a non-markdown file, or any removed identifier. The verify command is compared with the baseline: new failures mean BLOCKED, and a red baseline whose failures cannot be compared means UNKNOWN. Without a command, `git grep -w` must find each removed identifier zero times. |
| disposition | port | mechanism / reference / decision / none. The ref is checked to exist. |
| close | auto | When anything changed since C0: stage everything, `leak_scan.sh --staged`, then commit. |

Statuses: SKIPPED and DISABLED are set only by the orchestrator. BLOCKED belongs to the run, not to a pass.

## Deliberate departures from the prose skill

- `parallel_probe` exit 2 blocks the run. The prose only said it is "not quiet".
- The baseline at C0 is new: without it, "revert the causing change" has no referent when the repo was already red.
- On red, the orchestrator does not revert. It names the paths changed since C0 and blocks. Reverting needs knowledge of the cause, which is judgment.
- The disposition step validates a destination. It does not write governance itself. Phase C keeps it proposal-only.

## Out of Phase A

Candidate generators, LLM ports, patch validation, read-scope versus write-scope policy per pass, and multi-path runs. The caller loops over paths for now.

## Phase B

The owner's go: 「go」 (2026-10-05), on the proposal of generators, coverage and a hook preflight, in the order preflight, generators, coverage.

- Hook preflight. The trawl run (trawl-20261005-104906) did every pass and then the global pre-commit hook refused the close commit on a problem the tree already had. The hook now runs before blind-sweep. It sees the dirty tree staged in a temporary `GIT_INDEX_FILE`, so a hook that reads the staged diff sees what C0 will commit; one that reacts to the run's own later edits can still refuse at close.
- Generators, `scripts/candidates.py`, stdlib and textual:
  - ripple: one candidate per (changed mechanism, unchanged doc naming it), parsed from `drift_scan.sh`. The 60-line tail is gone; the full list lives in `candidates-<port>.json` in the run directory and the request inlines the first 40.
  - supersession: paths deleted or renamed away, their basenames, and definitions on the `-` side of the scope diff not re-added on the `+` side, kept only when `git grep` outside decisions, archive and failures still finds them.
  - deadcode: code files under the center whose stem no other tracked file names, and top-level definitions (TypeScript `export` forms included) whose name occurs once in the repo. Test files (`tests/`, `__tests__/`, `test_*`, `*_test.py`, `*.spec.*`, `*.test.*`) are never candidates: a runner loads them by glob. The tracked text is read once into a token index, so there is no file cap; a file over 1 MB or unreadable is counted as unobserved. The language lenses (vulture, knip) stay with the port: their setup asks the owner, which a script cannot.
  - First real run (xlsx-jsf-20261005-125833, TypeScript): the first version proposed 16 files, 11 of them `*.spec.ts`, left 150 of 350 files past its cap and proposed no definition at all, because its pattern missed `export function`. The rewrite proposes 9 on the same tree (6 files, 3 definitions) in 0.25 s, each one named nowhere else.
- Coverage. Candidates are generated once per port and kept in state, so a resubmit is checked against the ids the request showed. The answer maps every id to `acted | dismissed | surfaced | unobserved` with a note (required for the last two). An answer carrying `unobserved` is refused; the pass's count is `unobserved` dispositions + `extra_unobserved` + unscanned files. `CLEAN` with an `acted` candidate is refused. `skill_shape` keeps the plain schema.

