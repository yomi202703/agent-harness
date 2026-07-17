# Evaluation contract

A routing proposal is promotable only when the baseline SHA-256 still matches, all golden positives route, all golden negatives remain un-routed, recall and precision do not regress, and skill validation plus repository tests pass after application.

Add a regression example whenever a real correction is confidently attributed to routing. Reduce private transcript content to its minimum behavioral shape. Replay evaluates routing, not whether a thought becomes a commitment; `stream` must preserve the seed/commitment boundary.

## Falsifiable prediction and verdict

Every proposal carries a `predicted_impact` naming, at edit time, which cases the change is expected to fix (`expected_fixes`) and which it flags at risk of regressing (`at_risk_regressions`), plus a `rationale`. This is metadata only: it never gates auto-apply and is excluded from the proposal's dedup identity, so an existing clean proposal stays auto-applicable and its identity is unchanged. A malformed `predicted_impact` fails closed to empty sets and records `malformed_predicted_impact`, which routes the proposal to a question like any other risk reason.

The `verify` command runs this closure against real evidence: it reads stream events since the edit and, per named route, treats the route as passed when it drew invocations with no missed trigger and failed when a missed trigger persists, then records a `keep|revert|partial` verdict artifact under `90-system/harness/verdicts`. Because the deterministic route replay is independent of the edited description, the honest observation of a description edit is later trajectory behavior, not the golden replay. Verification is an observation and never mutates a target or proposal state.

`verify_prediction(predicted_impact, observed)` grades a stamped prediction against a later observation, where `observed` is `{passed, failed}` id lists from a fresh route replay of the named cases. The verdict weights regressions above fixes: any observed regression yields `revert` even when expected fixes landed; a predicted regression that did not occur while nothing was fixed also yields `revert`; verified fixes with no regression yield `keep`; otherwise `partial`. The asymmetry is deliberate and mirrors the reference mechanism (agentic harness engineering, arXiv 2604.25850 `verify_manifest.py`): a change that trades working behavior for new fixes is reverted. The function is pure; recording a verdict against a live proposal is a separate, explicit step and never mutates a target on its own.
