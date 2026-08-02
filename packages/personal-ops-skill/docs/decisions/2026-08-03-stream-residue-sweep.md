# 2026-08-03: Sweep the stream residue out of the instruction docs

## Context

`stream` was retired on 2026-07-23 and this package's instruction documents were never swept.
Eleven days later a blind sweep in the parent repository found them still describing the
retired skill as live, and left them alone because rewriting another package's four-role
records from outside reaches past that package's own governance
(`../../../../docs/decisions/units/d-ah-20260803-011.md`). The owner then ruled that it may.

What was still wrong, each verified against the tree rather than inferred:

| document | claim | what is true |
|---|---|---|
| `SETUP.md:3-9` | three canonical skills, `personal-ops` a live alias | `skills/` holds `self-model` and `self-harness` only |
| `SETUP.md:31,59,81,96,108` | five install and verify commands under `~/.agents/skills/stream/scripts/` | no `stream` link exists on any of the three runtime surfaces |
| `SETUP.md:36,85` | a stream-owned 03:00 LaunchAgent with `RunAtLoad` | no such plist in `~/Library/LaunchAgents`; nothing named `personal-ops-stream` is loaded |
| `SETUP.md:52-89` | a Claude Code lifecycle hook to install, as a JSON snippet | `hook_collect.py` is deleted and the hooks are out of `~/.claude/settings.json` |
| `SETUP.md:91-103` | an ActivityWatch importer | `attention_events.py` went with the skill |
| `AGENTS.md:3` | `stream` owns idea seeds, reviews, telemetry, investigations; put new storage under `skills/stream/` | none of those roles has an owner |
| `AGENTS.md:5` | `stream` proposes reversible behavioral experiments | `ownership.md:7` says no skill owns the investigation route |
| `docs/decisions/architecture.md` ADR-001, ADR-002, ADR-006 | the standing architecture record, naming `stream` canonical | superseded on 2026-07-23 and never updated |
| `.env.example:1-3` | two stream runtime locations | neither variable has a reader; only `PERSONAL_OPS_DEVICE` does |
| `docs/STATUS.md:12` | the package is integrated into `~/Projects/agent-harness` | it is at `~/harness/agent-harness` |
| `docs/STATUS.md:29` | the parent repository has no configured remote | it has one |

## Decision

Sweep the documents and leave the code. `SETUP.md` is rewritten around two skills, with the
retirement stated once at the top so a reader who remembers the third is not left guessing, and
with the collection section repointed at what actually collects: `self-harness` reading
`~/.claude/projects` and `~/.codex/sessions` directly, and `self-model` reading
`~/.claude/history.jsonl` plus the loopback ChatGPT collector. `AGENTS.md` names the two roles
and records that the retired ones are unowned. `architecture.md` gets ADR-008 rather than an
edit, because the ledger keeps superseded entries as history.

The dormant stream-routing code in `self_harness.py` stays. It is 16 call sites threaded
through `evaluate_turns`, the proposal path and missed-trigger collection, with about a dozen
test methods over it, it is gated off by `MEASURE_STREAM_AUTOROUTE`, and
`skills/self-harness/SKILL.md` already tells a reader that `review` and `verify` return a
disabled marker and why. That makes it dead weight rather than a false statement, which is a
different item with a different cost, and it keeps its own trigger in `docs/TODO.md`.

## Rejected

- Delete the stream code in the same pass. It would have made this a refactor with a test
  rewrite attached, under an instruction about documents, and the package's own TODO had
  already gated it behind a trigger that has not been declared fired.
- Edit ADR-001, ADR-002 and ADR-006 in place. `docs/decisions/README.md` says to keep
  superseded entries as history.
- Rewrite `SETUP.md`'s first-machine remote step because the parent now has a remote. That
  section addresses a machine that does not, which is what a setup document is for.
- Repoint the three self-model LaunchAgents while here. They are runtime state outside the
  repository and outside a documents instruction; the finding is recorded in TODO instead.

## Consequence

- A finding this sweep produced and did not cause: the three self-model plists still name
  `Projects/agent-harness` in `ProgramArguments`, a path that has not existed since the
  checkout moved, and `launchctl` says nothing about a plist whose program is absent. That is
  the measured reason the three agents are not loaded, and STATUS had been carrying it as a
  single undiagnosed bullet together with a separate `claude` CLI failure. The two are now
  separated in `docs/TODO.md`, with the order to attempt them in.
- The same class is live elsewhere in this package: every installer writes an absolute script
  path into a plist, so a move breaks all of them silently. `SETUP.md` now says so, which is
  the cheapest available guard and is not a fix.
- 107 tests pass unchanged, which is the correct result for a documents-only sweep and is not
  evidence that the documents are right.
