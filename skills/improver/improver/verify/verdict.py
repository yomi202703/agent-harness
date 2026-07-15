from __future__ import annotations

from typing import Any, Literal

Verdict = Literal["PROMOTE", "HOLD", "ROLLBACK"]


def to_verdict(
    *,
    achieves_intent: bool,
    confidence: float,
    regression_count: int,
    test_pass_rate: float | None = None,
    safety_violations: int = 0,
) -> tuple[Verdict, dict[str, Any]]:
    """Combine verify signals into a single verdict.

    Rules (Phase D MVP):
      - safety violation     → ROLLBACK
      - !achieves_intent     → ROLLBACK
      - regression > 0       → ROLLBACK
      - confidence < 0.5     → HOLD (uncertain)
      - test_pass_rate <0.8  → HOLD
      - else                 → PROMOTE
    """
    metrics = {
        "achieves_intent": achieves_intent,
        "confidence": confidence,
        "regression_count": regression_count,
        "test_pass_rate": test_pass_rate,
        "safety_violations": safety_violations,
    }
    if safety_violations > 0:
        return "ROLLBACK", metrics
    if not achieves_intent:
        return "ROLLBACK", metrics
    if regression_count > 0:
        return "ROLLBACK", metrics
    if confidence < 0.5:
        return "HOLD", metrics
    if test_pass_rate is not None and test_pass_rate < 0.8:
        return "HOLD", metrics
    return "PROMOTE", metrics


async def verify_change(
    *,
    plan_intent: str,
    before: str,
    after: str,
    changed_files: list[str],
    language: str = "python",
) -> dict[str, Any]:
    """End-to-end verify: synth tests + ab compare + verdict.

    Test execution is left to Codex (it has Bash); this function returns
    `tests` as proposals only, alongside the ab-comparison-based verdict.
    """
    from improver.verify.ab_runner import compare_before_after
    from improver.verify.test_synth import synthesize_tests

    ab = await compare_before_after(before=before, after=after, plan_intent=plan_intent)
    tests = await synthesize_tests(
        change_summary=plan_intent, changed_files=changed_files, language=language
    )

    verdict, metrics = to_verdict(
        achieves_intent=ab.get("achieves_intent", False),
        confidence=float(ab.get("confidence", 0.0)),
        regression_count=len(ab.get("regressions", [])),
    )
    return {
        "verdict": verdict,
        "metrics": metrics,
        "regressions": ab.get("regressions", []),
        "improvements": ab.get("improvements", []),
        "proposed_tests": tests.get("tests", []),
        "errors": [e for e in (ab.get("error"), tests.get("error")) if e],
    }
