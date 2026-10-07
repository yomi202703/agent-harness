# Shared skill policy: handoff

Updated: 2026-10-08. This is the current handoff; the
[inventory](plan/skill-policy-inventory.md) maps the implemented components.
Original reviews and reproductions remain under
`data/received/skill-sharing-20261007/` (local, gitignored).

## Current disposition

- Shared skill work is **unfinished**. TODO `t-ah-20261007-173245` remains
  `waiting_owner` for eight findings that repeated an earlier repair theme.
- The original global `core.hooksPath` transaction defect is repaired: the
  journal precedes the write, recovery covers the hook and both child
  transactions, and rollback preflights all three. Target-file binding,
  relative-path classification and unconditional included settings were also
  repaired. These scoped conclusions do not establish overall completion.
- Muse Spark round8d passed the focused correction and ran 45 harness tests.
  ChatGPT round8e returned **NOT PASS** for inactive conditional includes.
  ChatGPT round8d supplied only a preamble and is not a review verdict.
- Installation, audit and the live lifecycle check passed on 2026-10-07.
  These ordinary-path observations do not cover the eight cases below.
- One fresh herdr worker completed a skill-creation trial in isolation. It
  exercised the public lifecycle and an actual OpenCode catalog; native model
  use by Claude, Codex, Gemini, Grok and Pi was not demonstrated. Its evidence
  commit is `c5550dc1c0120612a95254c8a4c37bbe7ed0a87d` on the isolated trial
  branch, not landed on main.
- Implementation changes remain uncommitted in the main worktree. Inspect the
  diff before continuing; it also contains other sessions' work. The conditional
  include candidate described below is **not applied**.

## Open findings

These are reproduced cases, not conclusions about the whole architecture.
The existing owner decision on repeated findings is still pending; it does not
prevent independent investigation or unrelated work.

| Case | Observed gap | Repair direction already identified |
| --- | --- | --- |
| Protected files | Different regular-file bytes hash equally; adopt-state reports UNCHANGED and install replaces runtime content. | Include the root object's type and payload in hashing; exercise protected files through both operations. |
| Foreign discovery | OFF → foreign same-name directory → ON replaces the foreign directory. | Remove blanket replacement from registry edits; use ownership-aware installation. |
| Hook wiring | `hooks.toml` and the lifecycle Stop guard are outside the enforced source catalog. | Check the declarations, guard and actual event/command routes. |
| Dry-run parity | Dry-run accepts a foreign discovery path that the real operation refuses. | Plan the complete installation against the proposed registry without writes. |
| Indexed retirement | A staged registry removal passes while the old `SKILL.md` remains in the index and is absent only in the worktree. | Validate staged blobs independently of worktree existence. |
| Session barrier | New-ID clear/compact/fork payloads pass after startup repair. | Measure native cache transitions, then bind any required barrier to that cache lifetime. Actual native transitions are still unmeasured. |
| Named install bypass | A top-level function named `install` escapes the AST boundary check. | Exempt only `HarnessManager.install`; inspect other functions and module-level calls. |
| Conditional Git includes | An includeIf inactive in the harness repo becomes active elsewhere, where the newly appended direct hook overrides a foreign hook. | An isolated candidate conservatively refuses conditional includes reachable through ordinary includes; three current cases fail and three candidate cases pass. Review it before application. |

Evidence: [seven reproductions](../data/received/skill-sharing-20261007/repeated-findings-reproduced.json),
[conditional-include results](../data/received/skill-sharing-20261007/conditional-includes-proposal-results.json),
[unapplied candidate](../data/received/skill-sharing-20261007/conditional-includes-proposal.patch).

## Scope for the receiving session

The owner asked in the shown ChatGPT conversation to end the focused session at
a useful boundary and transfer the broader question to a main session. That
conversation's mention of remaining includes and relative paths predates the
later repairs above; it is not the current defect list.

**Unverified hypothesis:** local or client-specific implementations may make
independent ownership decisions about shared/global state. The Git finding is
evidence for its particular path, not proof of a repository-wide pattern.

The next investigation should inventory the repository before proposing
structural changes. Its deliverable is a matrix with:

| State / invariant | Intended authority and evidence | Writers | Readers | Scope and lifetime | Executable check or missing observation |
| --- | --- | --- | --- | --- | --- |
| One row per actual state or invariant | Settled decision, contract, or explicitly unknown | Code references and public entry points | Code references | Global, client, project, session, transaction | Existing command, concrete counterexample, or measurement still needed |

Start with the existing inventory, then cover registry/discovery/native policy,
project enrollment and session barriers, settings/hooks/MCP, ownership ledgers,
transactions/recovery, dry-run/audit and staged boundary checks. Include other
repository state owners found during the sweep. For each suspected duplicated
authority, scope leak or authority inversion, identify the conflicting paths
and reproduce the mismatch, or keep it labelled as a hypothesis. The current
source checker rejects known bypasses; it does not perform this architectural
analysis. This handoff records an investigation scope, not a structural design
decision or approval to apply the repeated fixes.

## Evidence index

- Focused verdicts: [Muse Spark round8d](../data/received/skill-sharing-20261007/opencode-native-round8d.md),
  [ChatGPT round8e](../data/received/skill-sharing-20261007/chatgpt-round8e.md).
  Frozen inputs are the corresponding `review-round8d-global-hooks-input.md`
  and `review-round8e-global-hooks-input.md` in the same directory.
- Ordinary lifecycle snapshot:
  [post-install check](../data/received/skill-sharing-20261007/lifecycle-after-public-install.json).
- Owner conversation: `chatgpt-handoff-20261008-all.txt` and
  `chatgpt-handoff-20261008-latest.txt` in that directory. Its adjacent capture
  manifest identifies the conversation and hashes the originals.
- Governance: `d-ah-20261007-173245` is the shared skill decision;
  `d-ah-20261007-201129` supersedes the initial Git-file binding decision via
  `r-ah-20261007-201231`. Existing decision and failure records are retained.
- Original logs needed for this handoff are copied into the evidence directory
  as `handoff-20261008-*.log`; the capture manifest lists which were available.

The raw evidence is local. A checkout without that directory needs the original
artifacts before relying on these verification claims.
