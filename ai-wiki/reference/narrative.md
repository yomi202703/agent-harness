# Narrative tree (primary layer)

The primary content unit — source md → problem-driven tree, plus its coverage QA and index maintenance. Read this when the user wants to draft a narrative from a source, re-measure coverage, or validate/lint the vault.

## Commands

Invoke via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH`.

| Command | Purpose |
|---|---|
| `narrative-draft <source.md> --slug <s> [--title <t>] [--no-coverage] [--no-holdout] [--mode peer] [--no-faithfulness] [--judge-model M] [--dry-run]` | LLM: source md → narrative tree (size-adaptive, coverage QA on by default). Auto-normalizes flattened `#` headings and drops back-matter (References/Acknowledgements/…). Pre-flight (no-LLM) attaches a `preflight` block + warnings (duplicated heading titles, off-topic tangents 余談/コメント返し/次回予告/中休み, `in_scope_ratio`); tangents kept, not dropped. `--dry-run`: pre-flight only, zero cost. `--judge-model M` (default sonnet): coverage judging runs on a different model from the opus generator. `--no-holdout`: skip the fresh-QA-set re-measure (`holdout_coverage_pct` vs in-sample `coverage_pct`). `--no-ingest-source`: skip archiving the source under `sources/`. `--mode peer`: one peer tree per major section, no master hub. Faithfulness runs by default (`--no-faithfulness` to skip): after commit a judge model checks each tree's atomic claims against its source (precision), AND runs a soundness pass over the synthesized `source_silent` spine edges (is "B follows from A" a valid problem-driven move, or a plausible confabulation) → `.narrative-faithfulness/`. Diagnostic, never auto-edits — it is the machine substitute for the source cross-check the user does not do (hard rule #5). Design WHY in `_dev/commands-rationale.md` + `_dev/decisions.md`. |
| `coverage-recheck <slug> [--source <md>] [--judge-model M]` | Measure-only coverage re-run over a committed tree (alias: `coverage-narrative`). Judges the cached QA set against the narrative and writes the gap report; never edits the tree, runs no remediation loop. The iterating form runs automatically inside `narrative-draft` — call this standalone to re-measure after a judge-model outage left coverage `unavailable` (`coverage_pct=null`, not 0%), or against a revised source. Judging is batched (20 QA/call) to stay inside the judge subprocess's timeout. `--source` only needed if no QA set is cached yet. |
| `narratives` | Validate narratives/, regenerate `_index.md` |
| `lint` | Dead-link report + regenerate `index.md` |

## narrative tree format

Enforced by `scripts/narrative.py`. Contract:

- Frontmatter (required): `type`, `slug`, `title`, `status` (`pilot|stable|frozen`), `created`, `updated`
- Sections: `## ROOT` required; `## 記法` (legend) recommended
- Bracketed symbols (fixed set): `[?] [??] [★] [◯] [✕] [∥] [⛔] [!] [∴] [⤴] [⤵] [⟳] [↺] [⊂] [⊕] [~]` — any other `[<sym>]` token fails validation. `[~]` = model-inferred link (edge the LLM synthesized that the source doesn't state explicitly; marks provenance, not confidence — surfaced by the default-on faithfulness check).
- Inline edge markers: `→`, `⇒` only
- Body style: 1–3 sentences per node, problem-driven edges, direct readability
- Forest peer: no cross-tree hierarchy; connect via `[[slug]]` wikilinks

Run `dispatcher.py narratives` after editing to validate.
