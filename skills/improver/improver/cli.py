from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any


def _add_repo(p: argparse.ArgumentParser) -> None:
    p.add_argument("--repo", default=".", help="Target project root (default: cwd)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="improver", description="Autonomous improvement loop.")
    sub = p.add_subparsers(dest="cmd")

    nxt = sub.add_parser("next", help="Discover + surface top backlog items")
    nxt.add_argument("--continue", dest="continue_", action="store_true")
    nxt.add_argument("--item-id", type=int, default=None)
    nxt.add_argument("--rediscover", action="store_true")
    _add_repo(nxt)

    cmp = sub.add_parser("complete", help="Mark a backlog item completed and emit wakeup request")
    cmp.add_argument("--item-id", type=int, required=True)
    cmp.add_argument("--verdict", choices=("PROMOTE", "HOLD", "ROLLBACK"), required=True)
    cmp.add_argument(
        "--interactive",
        action="store_true",
        help="Suppress scheduled_wakeup_request (for use inside interactive Codex sessions).",
    )
    _add_repo(cmp)

    bs = sub.add_parser("bootstrap", help="Set up a target project (.env + .gitignore + .improver/)")
    _add_repo(bs)

    fc = sub.add_parser("focus", help="Show what the developer is currently working on (git-derived)")
    _add_repo(fc)
    fc.add_argument("--days", type=int, default=14)

    ds = sub.add_parser("doc-state", help="Dump current doc_state (extracted promises with declared status)")
    _add_repo(ds)

    vfy = sub.add_parser("verify", help="Verify a change. Pass --intent OR --item-id to pull intent from backlog.")
    vfy.add_argument("--intent", default=None, help="Plan intent string. Required if --item-id not given.")
    vfy.add_argument("--item-id", type=int, default=None, help="Pull intent from backlog item (evidence.promise).")
    vfy.add_argument("--before-file", required=True)
    vfy.add_argument("--after-file", required=True)
    vfy.add_argument("--changed-files", nargs="*", default=[])
    vfy.add_argument("--language", default="python")
    _add_repo(vfy)

    # Top-level flags (legacy / no-subcommand fallback)
    p.add_argument("--continue", dest="continue_", action="store_true")
    p.add_argument("--item-id", type=int, default=None)
    p.add_argument("--rediscover", action="store_true")
    p.add_argument("--repo", default=".")
    p.add_argument("--output", choices=("json", "text"), default="json")
    return p


async def _run_next(ns: argparse.Namespace) -> dict[str, Any]:
    from improver.orchestrator import run_loop

    return await run_loop(
        repo=ns.repo,
        continue_=ns.continue_,
        item_id=ns.item_id,
        rediscover=ns.rediscover,
    )


async def _run_complete(ns: argparse.Namespace) -> dict[str, Any]:
    from improver.store.sqlite import Store
    from improver.bootstrap import resolve_db_path
    from improver.wakeup.scheduler import wakeup_request_for_promote

    db_path = resolve_db_path(getattr(ns, "repo", None))
    store = Store(path=db_path) if db_path else Store()
    await store.init()
    target_status = {
        "PROMOTE": "done",
        "HOLD": "open",
        "ROLLBACK": "open",
    }[ns.verdict]
    await store.set_status(ns.item_id, target_status)

    wakeup = None
    if ns.verdict == "PROMOTE" and not getattr(ns, "interactive", False):
        wakeup = wakeup_request_for_promote(completed_item_id=ns.item_id)

    return {
        "phase": "complete",
        "verdict": ns.verdict,
        "current_item_id": ns.item_id,
        "next_action": (
            "auto_continue" if ns.verdict == "PROMOTE" else
            "codex_execute" if ns.verdict == "HOLD" else
            "codex_reconsider"
        ),
        "scheduled_wakeup_request": wakeup,
    }


async def _run_verify(ns: argparse.Namespace) -> dict[str, Any]:
    from pathlib import Path

    from improver.bootstrap import resolve_db_path
    from improver.store.sqlite import Store
    from improver.verify.verdict import verify_change

    intent = ns.intent
    if intent is None and ns.item_id is not None:
        db_path = resolve_db_path(getattr(ns, "repo", None))
        store = Store(path=db_path) if db_path else Store()
        await store.init()
        item = await store.get(ns.item_id)
        if not item:
            return {"verdict": "ROLLBACK", "error": f"item_id={ns.item_id} not found in backlog"}
        ev = item.get("evidence", {}) or {}
        intent = ev.get("promise") or ev.get("title") or ""
        if not intent:
            return {"verdict": "ROLLBACK", "error": f"item_id={ns.item_id} has no evidence.promise to use as intent"}
    if not intent:
        return {"verdict": "ROLLBACK", "error": "either --intent or --item-id must be provided"}

    before = Path(ns.before_file).read_text()
    after = Path(ns.after_file).read_text()
    result = await verify_change(
        plan_intent=intent,
        before=before,
        after=after,
        changed_files=ns.changed_files,
        language=ns.language,
    )
    result["intent_source"] = "explicit" if ns.intent else f"backlog_item_{ns.item_id}"
    result["intent_used"] = intent[:200]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    ns = parser.parse_args(argv)
    cmd = ns.cmd or "next"

    # Auto-load .env (skill default + target repo override) into os.environ
    # BEFORE we import anything that reads env vars at module load time.
    from improver.env_loader import load_env, REQUIRED_KEYS
    import os
    repo_for_env = getattr(ns, "repo", None) or "."
    load_env(repo_for_env)
    missing = [k for k in REQUIRED_KEYS if not os.environ.get(k)]

    try:
        if cmd == "next":
            result = asyncio.run(_run_next(ns))
            if missing and cmd == "next":
                _annotate_setup_failure(result, missing, repo_for_env)
        elif cmd == "complete":
            result = asyncio.run(_run_complete(ns))
        elif cmd == "verify":
            result = asyncio.run(_run_verify(ns))
        elif cmd == "bootstrap":
            from improver.bootstrap import bootstrap_project
            result = bootstrap_project(ns.repo)
        elif cmd == "focus":
            from improver.discover.recency import collect_recency_signal
            result = asyncio.run(collect_recency_signal(ns.repo, days=ns.days))
        elif cmd == "doc-state":
            from improver.discover.doc_state import build_doc_state
            state = asyncio.run(build_doc_state(ns.repo))
            result = state.to_dict()
        else:
            parser.error(f"unknown command: {cmd}")
            return 2
    except KeyboardInterrupt:
        return 130

    output = getattr(ns, "output", "json")
    if output == "json":
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(f"phase: {result.get('phase')}\n")
        sys.stdout.write(f"next_action: {result.get('next_action')}\n")
        if result.get("scheduled_wakeup_request"):
            sys.stdout.write(f"wakeup: {result['scheduled_wakeup_request']}\n")
        briefing = result.get("briefing")
        if briefing:
            sys.stdout.write("\n=== Project Briefing ===\n")
            sys.stdout.write((briefing.get("narrative") or "").rstrip() + "\n")
            direction = briefing.get("next_step_direction") or {}
            if direction.get("summary"):
                sys.stdout.write("\n>>> Next step direction:\n")
                sys.stdout.write(f"{direction['summary']}\n")
                if direction.get("rationale"):
                    sys.stdout.write(f"  rationale: {direction['rationale']}\n")
            ctx = briefing.get("context_summary") or {}
            if ctx:
                sys.stdout.write(
                    f"\ncontext: docs={ctx.get('doc_coverage','?')} "
                    f"risk={ctx.get('risk_level','?')} "
                    f"themes={ctx.get('themes', [])}\n"
                )
            sys.stdout.write("\n=== Backlog top (decision system) ===\n")
        for item in result.get("backlog_top", []):
            sys.stdout.write(
                f"  - [{item.get('id')}] {item.get('kind')} (handler={item.get('suggested_handler')}): "
                f"{item.get('evidence')}\n"
            )
    return 0


def _annotate_setup_failure(result: dict[str, Any], missing: list[str], repo: str) -> None:
    """If required env keys are still unset, promote to top-level error.

    This catches the silent-failure case where doc extraction fails for every
    doc due to missing WORKER_LLM_* keys but the loop reports 'no open backlog items'.
    """
    result["setup_error"] = {
        "missing_keys": missing,
        "hint": (
            f"Run `improver bootstrap --repo {repo}` to copy the skill's .env into the target. "
            "If the values are present in .env but still missing here, the file may have unusual "
            "quoting — check `set -a && source .env && env | grep WORKER_LLM_` to verify."
        ),
    }
    result["next_action"] = "needs_setup"
