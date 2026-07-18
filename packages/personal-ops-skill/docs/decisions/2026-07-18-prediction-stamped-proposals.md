# Prediction-stamped proposals with a verdict loop

Self-harness proposals now carry a falsifiable prediction and can be graded against later evidence, transplanting the decision-observability mechanism from agentic harness engineering (arXiv 2604.25850) into the existing proposal pipeline.

## What changed

- The proposal schema carries `predicted_impact {expected_fixes, at_risk_regressions, rationale}`, stamped by `review()` from the missed-trigger routes. It is normalized fail-closed, excluded from the dedup identity, and non-gating, so existing clean proposals stay auto-applicable with unchanged identity and no persisted state migrates.
- `verify_prediction()` grades a stamped prediction into `keep|revert|partial`, weighting any observed regression above landed fixes. It is pure; recording a verdict is a separate step.
- The `verify` command runs that closure against real evidence and writes a verdict artifact under `90-system/harness/verdicts`. It never mutates a target or the cryptographic proposal state.

## Why these choices

- Non-gating and dedup-excluded so the hardened proposal state machine and its allowlist auto-apply path are untouched; the prediction is observability, not a new gate.
- The regression-above-fix asymmetry is deliberate: a change that trades working behavior for new fixes is reverted, which stops skills from accreting net-negative edits.
- Verify observes later trajectory behavior, not the deterministic golden replay, because `route_stream` uses hardcoded rules independent of the edited SKILL.md description; the replay cannot see a description edit's effect. This matches the reference mechanism's model of observing the next round's outcomes.

## Not done

The verdict is computed and recorded but not fed back into proposal state or an automatic revert; acting on a verdict stays a human step. The upstream edit-vs-retry classification (decide whether an edit is warranted before stamping it) is not implemented.
