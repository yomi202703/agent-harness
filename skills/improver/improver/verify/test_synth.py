from __future__ import annotations

from typing import Any

from improver.execute.gemma_subagent import gemma_subagent


async def synthesize_tests(
    *,
    change_summary: str,
    changed_files: list[str],
    language: str = "python",
) -> dict[str, Any]:
    """Ask gemma to propose test cases covering the change.

    Returns: {"status": "ok"|"error", "tests": [{"name", "intent", "code"}], "raw": ...}
    Phase D MVP: gemma proposes, Codex/human run them. Future: auto-execute.
    """
    task = (
        f"Propose unit test cases for the following change in {language}. "
        f"Focus on: golden path, edge cases, regression risk. "
        f"For each test, give a name, a one-line intent, and runnable code.\n\n"
        f"CHANGE SUMMARY:\n{change_summary}"
    )
    result = await gemma_subagent(task=task, kind="list", inputs=changed_files)
    if result["status"] != "ok":
        return {"status": "error", "tests": [], "error": result.get("error"), "raw": result.get("raw")}

    data = result["data"] or {}
    items = data.get("items") or []
    tests = []
    for it in items:
        if not isinstance(it, dict):
            continue
        tests.append({
            "name": it.get("name") or "unnamed",
            "intent": it.get("context") or it.get("intent") or "",
            "code": it.get("code") or it.get("body") or "",
        })
    return {"status": "ok", "tests": tests, "raw": result.get("raw")}
