<!-- repo-shape パス ── 散らかった tree を AI-native へ安全移行(git mv・可逆)。rika-chan の1パス手順。手順の真実はこの1箇所。 -->

# repo-shape

Fix an existing repo's mess by safely moving what is there one reversible step at a time, not by redesigning the tree on paper. Also lay the universal base into a new repo. Remedial - reshaping a real mess - is the primary case; do not let this drift into a greenfield scaffolder.

## Scope gate (check before anything else)
- git repo + clean working tree required: the safety model is git-mv + branch + revert. Not a git repo: offer the git-init skill and stop. Dirty tree: have the owner commit or stash first; never reshape on top of uncommitted work.
- Decide and execute the move; do not author the content of the files moved. CLAUDE.md text, the four-role governance docs, and the secret discipline (.gitignore / .env.example) belong to claude-md: compose it, never duplicate it.
- The owner is the審級. Present every proposed tree and every migration as a diff to ratify before it lands. Never self-approve a move.

## Two entrances
Both start by exploring: mandatory, never propose or lay a tree from assumptions. Read the existing tree, the current CLAUDE.md, the docs, and build config first; you cannot classify a mess or place base slots you have not seen. The settled tree always ends in a claude-md call: repo-shape moves the tree, then hands the result to claude-md to author the memory layer. Running repo-shape gets you claude-md: the owner does not invoke it separately.
- Remedial (primary): a repo with accumulated mess. Explore + classify what is there → propose a target tree → owner ratifies → migrate one category at a time → ripple-check pass → test → next category → once all categories land and the tree is settled, invoke claude-md to author CLAUDE.md + governance docs + the orientation map for the post-move tree.
- Preventive: an empty or day-0 repo. Lay the universal layer directly, no migration. Reserve unit-dependent slots empty → invoke claude-md to author the memory layer into the reserved slots.

## The universal layer (what repo-shape single-owns)
Fix only the unit-independent layer: names that do not depend on what the repo eventually judges or produces, so fixing them early causes no rework (G7 applied to directories). Reserve unit-dependent names as empty slots and defer their shape until the unit settles. A unit-independent slot is placed even when empty - an empty `docs/` or `tests/` is a correct end state, not a skip - and pre-existing artifacts that belong to a slot but sit flat at the repo root are consolidated into it as part of placement. "It already works flat" is not grounds to defer a universal slot; only the unit-dependent names below are reserved empty without placement.

Treat these canonical names as the default a real run confirms or adjusts, not as frozen law:
- the entry file: `AGENTS.md` carries the body and `CLAUDE.md` is a symlink to it, so a second copy of the same instructions is structurally impossible rather than merely absent. Codex reads `AGENTS.md`, Claude Code reads `CLAUDE.md`, and both then reach the same bytes. Place it as `AGENTS.md` plus `ln -s AGENTS.md CLAUDE.md`; where a real `CLAUDE.md` already exists, `git mv` it to `AGENTS.md` and symlink, never rewrite its body into a template. Content owned by claude-md.
- `.gitignore` / `.env.example` / `.env`: secret discipline owned by claude-md; ensure the slots exist and are placed.
- the gen/source firewall: the discipline repo-shape adds that claude-md is thin on. A trichotomy by "can I rewrite or regenerate this":
  - immutable inputs: given from outside, never written by code (`_data/raw/`). Touch nothing here.
  - regenerable derivations: produced by code, reproducible, disposable, gitignored (`_data/processed/`, build artifacts, re-runnable machine outputs). Safe to delete; never in git.
  - append-only evidence: produced once by a run or a human and not reproducible: run logs, recorded model outputs compared across versions, human reviews / GT. Never overwrite, never gitignore away. A naive source/generated split silently destroys this class.
  Hand-authored mutable artifacts (prompts, rubric, contract) are source: they live in the source layer, versioned, not in the firewall.
- source layer: the repo's actual logic (`src/`, `scripts/`, or module dirs); name varies. Generated artifacts never co-mingle with it.
- `tests/`
- exactly one governance dir holding `STATUS.md` / `TODO.md` / `decisions/` / `archive/`; structure owned by claude-md. The ROLE is canonical, the NAME is the repo's to choose, and the entry file must name where it is. `docs/` is the default for a repo with no existing convention, and `成果物/`「deliverables」 is a poor name for a new repo because it reads as output and collides with the `outputs/<unit>/` slot below. It is not grounds to rename an existing one: measured across this fleet the name varies six ways (`_dev/`, `docs/`, `成果物/`, `report/`, a nested `<module>/成果物/`, the repo root) while the role vocabulary converged with no template, and a check that hard-coded paths reported 8 of 18 repos as having no records when only 2 did. Propose a rename only when the repo has no written position on it; `lab_akatsuki_pipeline` decided against exactly this rename on 2026-07-03 and that decision stands. What repo-shape does enforce is that there is one, not several: a second directory holding the same roles is the defect to fix.
- the human-facing view layer: the view workspace(`.ivy/`。`.lavish/` を持つ repo はそちらが同じ役)holds the regenerated HTML views in ivy's genres: logic views (`logic-*`, how it works now) and live decision briefings (`decision-*`, while a decision is open). `narrative/` holds the repo-local 5th role (durable, frozen, append-only flow) plus the briefings ivy freezes at settle. repo-shape reserves and firewall-classifies the slots; ivy owns the view content (logic genre for `logic-*`, decision genre for `decision-*`), claude-md the governance-doc content. `narrative/` is append-only evidence: versioned, never overwrite, never gitignore. views are regenerable but committed not gitignored, an intentional exception because the view is a durable human surface, not disposable output.

Reserve but defer (unit-dependent): `outputs/<unit>/` and any serving/delivery/carve-out dirs: reserve the name, leave the internal shape until the unit settles.

Do not place these (judgment-specific - outside the base layer): `contract/` `factlayer/` `gt/` `spike/` `review_server/` `eval/` `access/`. Fix the base; a judgment layer adds its own delta on top.

## Safe-move procedure
Per category, in order, never skipping:
1. Confirm clean tree, on a dedicated branch (not the default). One category per step.
2. `git mv` the files: preserves history, reversible. Never delete-and-recreate.
3. Hand the moved set to the ripple-check pass (ripple-check.md) over the moved paths: imports, config, scripts, test fixtures, docs, names, persisted paths must all follow; do not reimplement it.
4. Run the repo's own tests / type-check. Green before the next category.
5. Present the diff; land only on ratify. Any step red → revert the branch.

## Crystallize names by running, not on paper
The discipline (firewall, early-fix / defer-settle, safe-move steps) is repo-independent and solid; the specific canonical names are n=1 and provisional. Run the minimal cycle on a real repo (classify → propose → ratify → migrate one category → ripple-check pass → test pass) to let the names settle against a real tree; do not present the name set as fixed before that run.

## Composition
- claude-md: owns memory-layer content (CLAUDE.md, four-role governance, orientation map) and secret discipline. repo-shape owns the tree-shape schema and calls claude-md for that content. Do not duplicate either single source.
- the ripple-check pass (ripple-check.md): owns reference-following after each move; never reimplement it.
- ivy: owns the view content in both genres: logic (`logic-*`, how it works now) and decision (`decision-*` briefings, frozen to `narrative/` at settle). repo-shape reserves the slots and fixes their firewall class; it never authors the views, and ivy defers slot placement back here. `narrative/` holds the repo-local 5th role plus ivy's frozen decision briefings.
