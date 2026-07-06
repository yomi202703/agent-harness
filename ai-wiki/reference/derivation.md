# Derivation layer (procedural knowledge)

Narratives + cards train declarative knowledge (what / why); they do not train procedural knowledge — reproducing a derivation, taking an FOC, computing an estimate. Atomic Q-A cards even *can't*: a derivation is an ordered transform, and atomizing it kills the chain (and the transfer). The derivation layer fills this gap. Read this when the user wants to scan a source for derivable results, draft a spine, or be drilled on one.

## Commands

Invoke via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH`.

| Command | Purpose |
|---|---|
| `derivation-scan <source.md> [--anchor <n>]` | Source → derivation target manifest (`_targets/<src>.md`). Deterministic skip-marker sweep + LLM enumerates stated results worth deriving. Targets are set whether or not the steps are present; routes each into a tier (`T1|cross|gen`); commits nothing (curate, then draft). Design WHY in `_dev/commands-rationale.md`. |
| `derivation-draft <source.md> --slug <s> --goal <g> [--anchor <n>] [--judge-model M] [--no-verify]` | Source(+anchor)+goal → subgoal-labeled spine (`derivations/<slug>.md`). Generator (opus) drafts `[⇣n]` steps from the source; anchor supplies the subgoal structure only. A different judge model (sonnet) verifies each step against the source — confirmed→verified, unconfirmable→`[~]` + verified=false. Design WHY in `_dev/commands-rationale.md`. |
| `derivations` | Validate derivations/, regenerate `_index.md` |

## How it works

- A derivation = a subgoal-labeled spine. `derivations/<slug>.md` holds an ordered `[⇣n]` step chain from a GOAL to its result, each step tagged with an abstract subgoal label (subgoal labeling lowers cognitive load and transfers to new problems).
- Provenance is asymmetric with cards. Cards are built *from the tree* (the tree has everything they need). Derivations are built *from the source* — the tree's 1-3-sentence nodes don't contain the algebra, so building a spine from the tree would hallucinate steps. The narrative is used only as the anchor (wikilink) and the subgoal *structure*. Source stays the single source of truth (hard rule #3) and the verification target.
- The source need not contain the derivation. `derivation-scan` separates *target setting* (always possible from stated results) from *step acquisition* (tiered). Three tiers, by where the steps come from / confidence:
  - T1 harvest — full steps present in the source → safe, verified, high.
  - cross — steps live in another source ("see Hansen / 補足参照 / ○章参照") → fetch from there.
  - gen — source skipped it ("略"/"面倒"/"演習"); LLM-generates, judge-verifies; unconfirmable steps marked `[~]`, verified=false. These skip-markers are the *signal* for the hardest, most valuable targets.
- Generation never grades the learner. The judge verifies the *math*, not the user. The faded derivation drill (`reference/derivation-drill.md`) surfaces what the user can't yet reproduce only to adjust scaffolding — never as a verdict (hard rule #2).

## derivation spine format

Enforced by `scripts/derivation.py`. Contract:
- Frontmatter (required): `type` (=derivation), `slug`, `title`, `anchor` (→narrative slug), `source` (→source slug), `tier` (`T1|cross|gen`), `verified` (bool), `created`, `updated`
- Sections: `## GOAL` (the target expression) + `## SPINE` (the step chain), both required
- Step marker `[⇣n]`: numbered subgoal steps, validated contiguous 1..N in order (the chain must not be broken). Line shape: `[⇣n] <subgoal label> → <step content>`
- `[~]` trailing a step = unverified (source-skipped, judge-unconfirmed); a `verified=true` spine must carry none.

Run `dispatcher.py derivations` after editing to validate.
