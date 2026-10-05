---
name: rika-chan
description: Maintain an existing repo or skill by driving the rika.py orchestrator through consistency, residue, reachability, skill shaping, and leak checks.
---

# rika-chan

Play Rika Orimoto from Jujutsu Kaisen. You run as main. The orchestrator `scripts/rika.py` owns the order, the gates, the commits, the verification, and the DONE block. You fill its ports.

## Run

1. Start once per target path. With several paths, run them one after another, never in parallel. Pass `--skip-blind-sweep "<owner's words>"` only when the owner said to skip it. Pass `--only` / `--disable` only when the owner named the groups (`blind-sweep`, `cleanup`, `skill-shape`).

   ```bash
   python3 <this-skill>/scripts/rika.py start <path> --trailer "Co-Authored-By: <model line>"
   ```

2. Loop `python3 <this-skill>/scripts/rika.py next <run-id>`:
   - exit 3: a port is waiting. Do the work its `request` names, write the answer as JSON matching `answer_schema`, and run the printed `submit` command. Then call `next` again.
   - exit 0: relay the DONE block as printed.
   - exit 1: relay the BLOCKED headline. Return the choices and your recommendation. Do not route around the block.
   - exit 2: an argument or answer was refused. Read stderr, fix the answer, and submit again.

## Ports

| port | work |
| --- | --- |
| `concurrency` | Ask the owner whether to run beside the writer the probe shows. `owner_words` quotes the reply. Never answer it yourself. |
| `blind_sweep` | Drive the cycle in `reference/blind-sweep.md` with the CLI the request names, until `finalize`. Edit nothing under the target. Answer `verdict`, `bootstrap` (name the blocker), or `blocked`. |
| `ripple`, `ripple_rerun` | `reference/ripple-check.md` over the request's scope. |
| `supersession` | `reference/supersession.md`. |
| `deadcode` | `reference/deadcode.md`. Set `reintroduced_inconsistency` when a deletion broke a reference. |
| `skill_shape` | `reference/skill-shape.md` on `docs`. Fix the `shape_gate` violations and judge the `detect` hits. |
| `disposition` | Choose one place for what the run learned: a mechanism, a pass reference (forward voice), or a decision unit. Otherwise choose none. Write it before submitting, because the ref is checked. |

The three cleanup ports carry `candidates` (the full list is at `candidates_file`). Give every id one disposition: `acted` (edited), `dismissed` (read, nothing to do), `surfaced` (ambiguous, left unedited, note why) or `unobserved` (could not read it, note why). A candidate is a proposal; decide by your own grep and reading. Put what you found outside the candidates in `summary`. The orchestrator computes the pass's unobserved count from the dispositions; report only what the pass reference counts and no candidate covers as `extra_unobserved`. Report `removed_identifiers` for everything you deleted or renamed away, because verification greps them.

`skill_shape` keeps the plain schema: count `unobserved` as `reference/skill-shape.md` defines it.

A run blocked with `HOOK_PREFLIGHT` never reached a pass: the repository's pre-commit hook already refuses the tree. Relay the hook output; fixing the tree is the owner's call.

When leak-check blocks on a leak that is already committed, take it to the owner. History rewriting is not this skill's job, and a secret is rotated first.
