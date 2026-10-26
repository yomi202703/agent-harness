# Candidate triage

The [CLI](../scripts/deadcode.py) owns scan coverage, baseline capture, isolated batch checks, failed-batch verification, rescans and report assembly. Its `scan`, `baseline`, `verify` and `report` help describes the executable interface.

## Caller choices

| Class | Evidence to seek | Disposition |
|---|---|---|
| Dynamic dispatch | getattr/eval, string registries, reflection, generated names, decorators, runtime plugins; text search and a working LSP index where available | Retain until the actual caller/root is established; absence of a text match is insufficient |
| Framework or hook entrypoint | pytest collection/fixtures, CLI main, package entrypoints, framework discovery, settings/hooks JSON, git hooks, CI, registry and contracts | Treat configuration or convention as a caller; explain it even if a detector cannot |
| External consumer | Published exports, public API, another repository, manual invocation, documented operations | Local zero-call evidence is insufficient; clarify the contract before removal |
| Test-only | Production candidate whose only literal caller is its own test; independent review of tests and production roots | A test demonstrates a contract, not uselessness; decide whether that contract remains needed |
| Genuinely orphan | No callers after configuration, documentation, framework, dynamic and external review; no required artifact role | Choose a small reversible batch and existing verification commands that exercise its wiring |

A test file may be a framework entrypoint even if its body is never referenced. A reference document can be needed without a link. Basename collisions and comment mentions can hide candidates. A live reference in another orphan can also hide a transitive dead island. Interpret the rescan in that context; text findings do not establish graph reachability.

Use lexical imports/locals and unreachable code as the first review candidates, then symbols/exports, then literal file/script candidates. Never promote an uncertain dynamic/public candidate just to fill a batch. Decide whether integration, build or type checks exercise the actual contract; a passing suite alone cannot establish that an external contract is unused. Do not substitute a passing command for a failed or unavailable check; the receipt records checks red at baseline as existing failures that verify nothing, and baseline refuses a batch whose every `--check` is red. Interpret failed verification when explaining why a candidate remains retained. Choose whether the remaining callers warrant another batch under the repository's authority rules.

## Lineage

These caller choices draw dynamic/framework review from openshift/lightspeed-service and laurigates/claude-plugins; test-only and LSP sanity from blackwell-systems/agent-lsp; independent reference checks from simota/agent-skills; and confidence batches from ceptln/quota-burner and jeremylongshore/tons-of-skills-marketplace. The executable workflow incorporates baseline/per-deletion verification and revert from affaan-m/ECC, typecheck rollback from code-yeongyu/oh-my-openagent, and report-first evidence and no installation from kenlin8827/opencode-prime. The source paths and line citations are indexed in consolidation.md. These are selected workflow elements, not copied code.
