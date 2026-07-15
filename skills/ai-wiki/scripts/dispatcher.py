#!/usr/bin/env python3
"""Dispatcher: slash-command → script routing (v5, SPEC §13.2).

Usage:
    python dispatcher.py <command> [command-args...]

Commands (v5):
    ingest <arxiv:ID | path/to.md>
    status
    lint                         — regenerate index.md, return dead_link report
    pillars [--top-n N]
    narratives                   — validate narratives/, regenerate forest index
    narrative-draft <source.md>  — source md → narrative tree
    narrative-split <slug> --section <H2> — split a bloating narrative
    coverage-recheck <slug>      — measure-only QuestEval coverage re-run (no tree edit; alias: coverage-narrative)
    pipeline                     — ingest → lint → narratives (v5)
    card-draft <slug> [--model <m>] — symbol-walk the tree → exhaustive atomic Q-A deck
    card-add --slug <s> --front <q> --back <a> — append one card by hand (rare)
    cards [<slug>]               — dump deck(s) as JSON
    derivation-scan <source.md> [--anchor <n>] — source → derivation target manifest (台帳)
    derivation-draft <source.md> --slug <s> --goal <g> [--anchor <n>] [--judge-model M]
                                 — source(+anchor)+goal → subgoal-labeled spine (judge-verified)
    derivations                  — validate derivations/, regenerate _index.md
    subject-dag-render <slug>    — maps/<slug>.json → 静的 HTML + maps/_index.md 再生成
    subject-dag-validate <slug>  — maps/<slug>.json を検証 (未配線 tree warning 含む)
    subject-dags                 — 全マップ validate + maps/_index.md 再生成
    problem-set-validate <dir>   — validate problem/answer/manifest structure
    problem-set-diff <old> <new> — preservation metrics for revisions

v5 paradigm (REQUIREMENTS §14): concepts/ 廃止、ai-digest 独立化。
`enrich`, `project`, `coverage`, `research`, `ingest --from-digest`
はこの版で全削除された。`drill` の自動採点ループも削除。代わりに card-draft が
narrative tree の記号([?][★][⟳]…)を決定論的に walk して網羅的な暗記デッキを生成
(網羅は構造保証、LLMは清書のみ)。card-add は手動の補助で、discovery drill が
最初の習得でつまずきから誤概念カードを mint する (SKILL.md "Cards" / discovery
drill / hard rule #2 参照)。

All commands accept --vault PATH (default: $AI_WIKI_ROOT or ~/ai-wiki).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card_draft as mod_card_draft  # noqa: E402
import cards as mod_cards  # noqa: E402
import coverage_qa as mod_coverage_qa  # noqa: E402
import derivation as mod_derivation  # noqa: E402
import derivation_draft as mod_derivation_draft  # noqa: E402
import derivation_scan as mod_derivation_scan  # noqa: E402
import ingest as mod_ingest  # noqa: E402
import narrative as mod_narrative  # noqa: E402
import narrative_draft as mod_narrative_draft  # noqa: E402
import pillars as mod_pillars  # noqa: E402
import pipeline as mod_pipeline  # noqa: E402
import problem_set_diff as mod_problem_set_diff  # noqa: E402
import problem_set_validate as mod_problem_set_validate  # noqa: E402
import schema as mod_schema  # noqa: E402
import subject_dag as mod_subject_dag  # noqa: E402
from vault import Vault  # noqa: E402


def cmd_ingest(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py ingest")
    p.add_argument("source", help="arxiv:XXX | path/to.md")
    p.add_argument("--vault", default=None)
    p.add_argument("--ingested-from", default="manual", dest="ingested_from")
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_ingest.ingest(vault, args.source, ingested_from=args.ingested_from)


def cmd_status(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py status")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    manifest = vault.read_manifest()
    narratives = [s for s in vault.list_pages("narrative") if not s.startswith("_")]
    return {
        "vault_root": str(vault.root),
        "counts": {
            "narratives": len(narratives),
            "sources": len(vault.list_pages("source")),
            "notes": len(vault.list_pages("note")),
        },
        "manifest_last_ingest": manifest.get("last_ingest"),
        "manifest_sources": len(manifest.get("sources", {})),
    }


def cmd_lint(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py lint")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    mod_schema.update_index(vault)
    return mod_schema.lint(vault)


def cmd_pillars(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py pillars")
    p.add_argument("--top-n", type=int, default=20, dest="top_n")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_pillars.compute_pillars(vault, top_n=args.top_n)


def cmd_narratives(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py narratives")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_narrative.narratives_summary(vault)


def cmd_coverage_narrative(argv: list[str]) -> dict:
    # Measure-only coverage pass over an already-committed tree: judge the cached
    # QA set against the narrative and write the gap report. Never mutates the
    # tree and runs no remediation loop — this is the standalone re-measure to
    # call after a judge-model outage produced an `unavailable` result, without
    # regenerating the whole tree. Aliased as `coverage-recheck`.
    p = argparse.ArgumentParser(prog="dispatcher.py coverage-recheck")
    p.add_argument("slug", help="narrative slug to evaluate")
    p.add_argument("--source", default=None,
                   help="path to original md source (required only if no QA set is cached yet)")
    p.add_argument("--regenerate-qa", action="store_true",
                   help="force regeneration of QA set even if cached")
    p.add_argument("--judge-model", default=mod_coverage_qa.DEFAULT_JUDGE_MODEL,
                   help="model that judges coverage (default sonnet)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_coverage_qa.run_coverage(
        vault,
        slug=args.slug,
        source_path=args.source,
        regenerate_qa=args.regenerate_qa,
        judge_model=args.judge_model,
    )


def cmd_pipeline(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py pipeline")
    p.add_argument("--arxiv", action="append", default=None,
                   help="arxiv:<id> to ingest (repeat for multiple)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_pipeline.run_pipeline(
        vault,
        arxiv_refs=args.arxiv,
        dry_run=args.dry_run,
    )


def cmd_narrative_draft(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py narrative-draft")
    p.add_argument("source", help="path to markdown source file")
    p.add_argument("--slug", default=None, help="base slug (default: from filename)")
    p.add_argument("--title", default=None, help="display title (default: first `#` heading)")
    p.add_argument("--no-cove", action="store_true",
                   help="skip the final CoVe consistency cleanup")
    p.add_argument("--no-coverage", action="store_true",
                   help="skip the QuestEval iterative remediation (no gap check, no fix)")
    p.add_argument("--coverage-threshold", type=float, default=0.95,
                   help="coverage ratio (0.0-1.0) below which QuestEval will iterate (default 0.95)")
    p.add_argument("--max-iterations", type=int, default=3,
                   help="max QuestEval remediation rounds per narrative (default 3)")
    p.add_argument("--no-holdout", action="store_true",
                   help="skip hold-out validation (the honest out-of-sample coverage "
                        "measured on a fresh QA set the fixer never optimized against)")
    p.add_argument("--dry-run", action="store_true", help="parse + classify, no LLM calls")
    p.add_argument(
        "--force-strategy",
        choices=["single", "chunked", "hierarchical"],
        default=None,
    )
    p.add_argument(
        "--mode",
        choices=["auto", "peer"],
        default="auto",
        help="auto: one tree per source (size-based). peer: one independent "
             "peer tree per major section, no master hub (for multi-section papers)",
    )
    p.add_argument(
        "--no-faithfulness",
        action="store_true",
        help="skip the default-on post-commit faithfulness check (judge each "
             "tree's claims against its source for precision + a soundness pass "
             "over the synthesized spine edges). On by default: it is the machine "
             "substitute for the source cross-check the user does not do",
    )
    p.add_argument(
        "--judge-model",
        default=None,
        help="model for the coverage judge AND the faithfulness judge (default: "
             "sonnet — a different model from the opus generator, to avoid "
             "self-preference bias / in-context reward hacking when grading own output)",
    )
    p.add_argument(
        "--annotate-inferred",
        action="store_true",
        help="mark synthesized spine edges in-tree with [~] (forces the "
             "faithfulness check even under --no-faithfulness); idempotent, "
             "validates before rewriting",
    )
    p.add_argument(
        "--no-ingest-source",
        action="store_true",
        help="do not archive the source under sources/ after a successful draft "
             "(by default the source is stored idempotently as the verify-against truth)",
    )
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_narrative_draft.narrative_draft(
        vault,
        source_path=args.source,
        slug=args.slug,
        title=args.title,
        use_cove=not args.no_cove,
        run_coverage=not args.no_coverage,
        coverage_threshold=args.coverage_threshold,
        max_iterations=args.max_iterations,
        holdout=not args.no_holdout,
        dry_run=args.dry_run,
        force_strategy=args.force_strategy,
        mode=args.mode,
        run_faithfulness=not args.no_faithfulness or args.annotate_inferred,
        judge_model=args.judge_model,
        annotate_inferred=args.annotate_inferred,
        ingest_source=not args.no_ingest_source,
    )


def cmd_narrative_split(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py narrative-split")
    p.add_argument("slug", help="source narrative slug (the bloating parent)")
    p.add_argument("--section", required=True,
                   help="`## <header>` text to extract (exact match on the H2 header)")
    p.add_argument("--new-slug", default=None,
                   help="slug for the extracted tree (default: <parent>-<section-slug>)")
    p.add_argument("--no-cove", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_narrative_draft.narrative_split(
        vault,
        parent_slug=args.slug,
        section_heading=args.section,
        new_slug=args.new_slug,
        use_cove=not args.no_cove,
        dry_run=args.dry_run,
    )


def cmd_card_add(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py card-add")
    p.add_argument("--slug", required=True, help="narrative slug the card came from (deck file)")
    p.add_argument("--front", required=True, help="cue: the question / description")
    p.add_argument("--back", required=True, help="answer: the term / causal explanation")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_cards.add_card(vault, slug=args.slug, front=args.front, back=args.back)


def cmd_cards(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py cards")
    p.add_argument("slug", nargs="?", default=None, help="deck to dump (default: all decks)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_cards.list_cards(vault, slug=args.slug)


def cmd_card_draft(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py card-draft")
    p.add_argument("slug", help="narrative slug to generate a deck for (symbol-walk)")
    p.add_argument("--model", default=None, help="LLM model override (default: opus)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_card_draft.draft_cards(vault, args.slug, model=args.model)


def cmd_derivation_scan(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py derivation-scan")
    p.add_argument("source", help="path to source md (or source slug already in vault)")
    p.add_argument("--anchor", default=None, help="narrative slug to anchor targets to")
    p.add_argument("--model", default=None, help="LLM model override (default: sonnet)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_derivation_scan.scan(
        vault, args.source, anchor=args.anchor, model=args.model
    )


def cmd_derivation_draft(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py derivation-draft")
    p.add_argument("source", help="path to source md (or source slug already in vault)")
    p.add_argument("--slug", required=True, help="output derivation slug")
    p.add_argument("--goal", required=True, help="the result to derive (free text)")
    p.add_argument("--anchor", default=None, help="narrative slug for subgoal structure")
    p.add_argument("--model", default=None, help="generator model (default: opus)")
    p.add_argument("--judge-model", default=None, dest="judge_model",
                   help="verification judge model (default: sonnet — a DIFFERENT "
                        "model from the opus generator, to avoid self-preference bias)")
    p.add_argument("--no-verify", action="store_true",
                   help="skip judge verification (trust generator's self-reported "
                        "grounding; not recommended for gap-tier derivations)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_derivation_draft.draft(
        vault, args.source, slug=args.slug, anchor=args.anchor, goal=args.goal,
        model=args.model, judge_model=args.judge_model, verify=not args.no_verify,
    )


def cmd_derivations(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py derivations")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_derivation.derivations_summary(vault)


def cmd_subject_dag_render(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py subject-dag-render")
    p.add_argument("slug", help="dag slug (maps/<slug>.json, '.json' optional)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_subject_dag.render(vault.root, args.slug)


def cmd_subject_dag_validate(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py subject-dag-validate")
    p.add_argument("slug", help="dag slug (maps/<slug>.json, '.json' optional)")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    dag = mod_subject_dag.load(vault.root, args.slug)
    if dag is None:
        return {"ok": False, "error": f"not found: {args.slug}"}
    return mod_subject_dag.validate(dag, vault.root)


def cmd_subject_dags(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py subject-dags")
    p.add_argument("--vault", default=None)
    args = p.parse_args(argv)
    vault = Vault(root=args.vault) if args.vault else Vault()
    return mod_subject_dag.validate_all(vault.root)


def cmd_problem_set_validate(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py problem-set-validate")
    p.add_argument("set_dir", type=Path)
    p.add_argument("--strict-warnings", action="store_true")
    args = p.parse_args(argv)
    result = mod_problem_set_validate.validate(args.set_dir.expanduser().resolve())
    if args.strict_warnings and result.get("warnings"):
        result["valid"] = False
        result["strict_warning_failure"] = True
    return result


def cmd_problem_set_diff(argv: list[str]) -> dict:
    p = argparse.ArgumentParser(prog="dispatcher.py problem-set-diff")
    p.add_argument("original", type=Path)
    p.add_argument("revised", type=Path)
    p.add_argument("--min-line-retention", type=float, default=0.0)
    p.add_argument("--max-abs-question-delta", type=int, default=None)
    p.add_argument("--diff-output", type=Path, default=None)
    args = p.parse_args(argv)
    original = args.original.expanduser().resolve()
    revised = args.revised.expanduser().resolve()
    if not original.exists() or not revised.exists():
        return {"ok": False, "error": "both paths must exist"}
    result, diff = mod_problem_set_diff.compare(original, revised)
    failures = []
    if float(result["line_retention"]) < args.min_line_retention:
        failures.append("line-retention-below-threshold")
    if args.max_abs_question_delta is not None and abs(int(result["question_delta"])) > args.max_abs_question_delta:
        failures.append("question-delta-above-threshold")
    if args.diff_output:
        output = args.diff_output.expanduser().resolve()
        output.write_text(diff, encoding="utf-8")
        result["diff_output"] = str(output)
    result["failures"] = failures
    result["ok"] = not failures
    return result


COMMANDS = {
    "problem-set-validate": cmd_problem_set_validate,
    "problem-set-diff": cmd_problem_set_diff,
    "subject-dag-render": cmd_subject_dag_render,
    "subject-dag-validate": cmd_subject_dag_validate,
    "subject-dags": cmd_subject_dags,
    "ingest": cmd_ingest,
    "card-add": cmd_card_add,
    "card-draft": cmd_card_draft,
    "cards": cmd_cards,
    "derivation-scan": cmd_derivation_scan,
    "derivation-draft": cmd_derivation_draft,
    "derivations": cmd_derivations,
    "status": cmd_status,
    "lint": cmd_lint,
    "pillars": cmd_pillars,
    "narratives": cmd_narratives,
    "narrative-draft": cmd_narrative_draft,
    "narrative-split": cmd_narrative_split,
    "pipeline": cmd_pipeline,
    "coverage-recheck": cmd_coverage_narrative,
    "coverage-narrative": cmd_coverage_narrative,  # back-compat alias
}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        print("\nAvailable commands:")
        for name in COMMANDS:
            print(f"  {name}")
        return
    cmd_name = sys.argv[1]
    rest = sys.argv[2:]
    if cmd_name not in COMMANDS:
        print(f"unknown command: {cmd_name}", file=sys.stderr)
        sys.exit(2)
    result = COMMANDS[cmd_name](rest)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
