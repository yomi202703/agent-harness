# Candidate to verified deletion

A scan is a candidate inventory. Check each detector's status first; retain the reason for every `not_run`. A missing detector and an empty successful result must remain distinguishable in the report. Keep the original scan and read the evidence at the recorded source location.

## Triage

| Class | Evidence to seek | Disposition |
|---|---|---|
| Dynamic dispatch | getattr/eval, string registries, reflection, generated names, decorators, runtime plugins; grep and a working LSP index where available | Retain until the actual caller/root is established; absence of a text match is insufficient |
| Framework or hook entrypoint | pytest collection/fixtures, CLI main, package entrypoints, framework discovery, settings/hooks JSON, git hooks, CI, registry and contracts | Treat configuration or convention as a caller; record it even if a detector cannot |
| External consumer | Published exports, public API, another repository, manual invocation, documented operations | Local zero-call evidence is insufficient; clarify the contract before removal |
| Test-only | Production candidate whose only literal caller is its own test; independently inspect tests and production roots | A test demonstrates a contract, not uselessness; decide whether that contract remains needed |
| Genuinely orphan | No callers after configuration, documentation, framework, dynamic and external review; no required artifact role | Eligible for a reversible batch, with evidence and the repository's verification commands |

The scanner's `classification` is provisional. A test file itself may be a framework entrypoint even if its body is never referenced. A reference document can be needed without a link. Basename collisions and mentions in comments can hide candidates. A live reference in another orphan can also hide a transitive dead island: rescan after a verified batch. Do not equate an orphan text finding with graph reachability.

## Batches and verification

Establish a clean, understood baseline and record its revision and existing failures. Review high confidence lexical imports/locals and unreachable code first; then medium confidence symbols/exports; then low confidence literal file/script candidates. Never promote an uncertain dynamic/public candidate just to fill a batch. Group by one reason and one verification scope so a failure has a small revert surface.

Choose the repository's commands before editing. In agent-harness, each affected skill batch runs `python3 -m pytest -q skills/NAME/scripts/tests` where that suite exists, then `python3 scripts/skillctl.py validate --all` and `python3 scripts/render_harness.py --check`. For this skill the first command is `python3 -m pytest -q skills/deadcode/scripts/tests`. Also run any existing integration/build/typecheck command that exercises the candidate's wiring. A passed test suite alone cannot prove an external contract unused. Do not invent a passing substitute for a failed or unavailable check.

Keep each batch's diff isolated from unrelated changes. Run the recorded checks after the batch. On a red check revert only that batch (restore the saved diff or revert its isolated commit), rerun the baseline checks, and retain the candidate with the failure evidence. Never reset unrelated work. Rescan after success, inspect remaining callers, and record what disappeared or remained. Stop on a recurring theme from an earlier fix round and ask the owner, as Authority requires.

## Approval boundary

The local source of authority is `harness/global/CLAUDE.md`, “Authority” (d-ah-20261006-150646). A session decides and reports which fix, next step and whether to run another batch. Deleting a tracked file inside a lane is reversible through git and is the session's call. Only landing work on main and irreversible acts (deleting unrecoverable data, force-pushing, publishing off-machine, nonrefundable spending) belong to the owner, together with the recurring-finding case above and any narrower owner rule. Upstream skills' approval-before-every-delete defaults do not override this repository's boundary. The scanner itself makes no edits or deletion decisions.

## Report shape and lineage

Report root/revision, detector versions/status/reasons, counts by unit, per-candidate subject/evidence/confidence/triage, kept reasons, each batch's diff or commit, exact verification commands/results and any reverted batch. Separate coverage UNKNOWN from a successful zero. Do not post externally without authorization.

This protocol takes dynamic/framework review from openshift/lightspeed-service and laurigates/claude-plugins; test-only and LSP sanity from blackwell-systems/agent-lsp; independent reference checks from simota/agent-skills; confidence batches from ceptln/quota-burner and jeremylongshore/tons-of-skills-marketplace; baseline/per-deletion verification and revert from affaan-m/ECC; typecheck rollback from code-yeongyu/oh-my-openagent; report-first evidence and no installation from kenlin8827/opencode-prime. The source paths and line citations are indexed in consolidation.md. These are selected workflow elements, not code copied from their implementations.
