<!-- repo-shape パス ── 散らかった tree を AI-native へ安全移行(git mv・可逆)。rika-chan の1パス手順。手順の真実はこの1箇所。 -->

# repo-shape

Fix an existing repo's mess by safely moving what is there one reversible step at a time, not by redesigning the tree on paper. Also lay the universal base into a new repo. Remedial - reshaping a real mess - is the primary case; do not let this drift into a greenfield scaffolder.

## Scope gate (check before anything else)
- git repo + clean working tree required: the safety model is git-mv + branch + revert. Not a git repo: offer the git-init skill and stop. Dirty tree: have the owner commit or stash first; never reshape on top of uncommitted work.
- Decide and execute the move; do not author the content of the files moved. CLAUDE.md text, the four-role governance docs, and the secret discipline (.gitignore / .env.example) belong to claude-md: compose it, never duplicate it.
- The owner is the審級. Present every proposed tree and every migration as a diff to ratify before it lands. Never self-approve a move.

## Order of the four questions
Ask these in order before proposing a tree; each one decides a slot and the later ones do not override the earlier:
1. Does it hold real data? If yes the gen/source firewall is mandatory, in three classes. A source-versus-generated split silently destroys the third.
2. Is there a surface a human looks at daily? If yes place the view workspace, if no place nothing. An empty view slot is residue a later reader has to interpret.
3. Does this repo own the ledger it reads? If not, one pointer file, never a copy.
4. Does the mechanism that fills this slot still exist? Adoption count cannot answer this: a retired mechanism keeps its adopters. `_dev/grill/` scored 4 with its producer already gone.

## Two entrances
Both start by exploring: mandatory, never propose or lay a tree from assumptions. Read the existing tree, the current CLAUDE.md, the docs, and build config first; you cannot classify a mess or place base slots you have not seen. The settled tree always ends in a claude-md call: repo-shape moves the tree, then hands the result to claude-md to author the memory layer. Running repo-shape gets you claude-md: the owner does not invoke it separately.
- Remedial (primary): a repo with accumulated mess. Explore + classify what is there → propose a target tree → owner ratifies → migrate one category at a time → ripple-check pass → test → next category → once all categories land and the tree is settled, invoke claude-md to author CLAUDE.md + governance docs + the orientation map for the post-move tree.
- Preventive: an empty or day-0 repo. Lay the universal layer directly, no migration. Reserve unit-dependent slots empty → invoke claude-md to author the memory layer into the reserved slots.

## The universal layer (what repo-shape single-owns)
Fix only the unit-independent layer: names that do not depend on what the repo eventually judges or produces, so fixing them early causes no rework (G7 applied to directories). Reserve unit-dependent names as empty slots and defer their shape until the unit settles. A unit-independent slot is placed even when empty - an empty `docs/` or `tests/` is a correct end state, not a skip - and pre-existing artifacts that belong to a slot but sit flat at the repo root are consolidated into it as part of placement. "It already works flat" is not grounds to defer a universal slot. Two kinds of name are exempt from placement: the take-only-when-needed group below, which is placed when the repo has that surface and otherwise not at all, and unit-dependent names, which are reserved without placement.

Every name below carries its measured adoption across the 13 owner-authored repos of this fleet, counted 2026-07-30 (third-party clones excluded, since they are evidence about their authors and not about this convention). A slot at 10/13 is a convention; one at 2/13 is a shape two repos happened to need. Place the first by default and the second only when the repo asks for it. Re-measure before trusting these numbers: the count is a snapshot, and the point of carrying it is that a name with no adopters is visible as such instead of reading like law.

Treat these canonical names as the default a real run confirms or adjusts, not as frozen law:
- the entry file (12/13): `AGENTS.md` carries the body and `CLAUDE.md` is a symlink to it, so a second copy of the same instructions is structurally impossible rather than merely absent. Codex reads `AGENTS.md`, Claude Code reads `CLAUDE.md`, and both then reach the same bytes. Place it as `AGENTS.md` plus `ln -s AGENTS.md CLAUDE.md`; where a real `CLAUDE.md` already exists, `git mv` it to `AGENTS.md` and symlink, never rewrite its body into a template. Content owned by claude-md.
- `.gitignore` / `.env.example` / `.env`: secret discipline owned by claude-md; ensure the slots exist and are placed.
- the gen/source firewall: the discipline repo-shape adds that claude-md is thin on. A trichotomy by "can I rewrite or regenerate this":
  - immutable inputs: given from outside, never written by code (`_data/raw/`). Touch nothing here.
  - regenerable derivations: produced by code, reproducible, disposable, gitignored (`_data/processed/`, build artifacts, re-runnable machine outputs). Safe to delete; never in git.
  - append-only evidence: produced once by a run or a human and not reproducible: run logs, recorded model outputs compared across versions, human reviews / GT. Never overwrite, never gitignore away. A naive source/generated split silently destroys this class.
  Hand-authored mutable artifacts (prompts, rubric, contract) are source: they live in the source layer, versioned, not in the firewall.
- source layer: the repo's actual logic; name varies and the fleet splits (`src/` 2/13, `scripts/` 6/13, module dirs elsewhere), so do not impose `src/`. Generated artifacts never co-mingle with it.
- `tests/` (6/13)
- `_dev/` (10/13, the most adopted directory in the fleet): the in-progress working area, distinct from the governance dir because its contents are drafts rather than the record. `_dev/plan/` (7 of the 10) holds the settled `<topic>-design.md` / `<topic>-impl.md` pair and is named directly by the global doctrine; `_dev/archive/` (5) freezes work when it settles. Do not place `_dev/grill/`: the grill intake was retired on 2026-07-30 for superpowers as it ships (d-ah-20260730-031), 3 of the 4 directories carrying the name are already empty, and the 21 trees they held sit in `_dev/archive/grill/`. A slot whose producer is gone is residue, not structure. Three repos also keep the four governance roles here, which is what makes `_dev/` a governance dir in those repos and not in the others: the role decides, never the name. Do not place it empty in a repo that has no drafts yet, and never gitignore it wholesale ── plan and grill docs are the reasoning a later session cannot reconstruct.
- exactly one governance dir holding `STATUS.md` / `TODO.md` / `decisions/` / `archive/`; structure owned by claude-md. The ROLE is canonical, the NAME is the repo's to choose, and the entry file must name where it is. `docs/` is the default for a repo with no existing convention, and `成果物/`「deliverables」 is a poor name for a new repo because it reads as output and collides with the `outputs/<unit>/` slot below. It is not grounds to rename an existing one: measured across this fleet the name varies six ways (`_dev/`, `docs/`, `成果物/`, `report/`, a nested `<module>/成果物/`, the repo root) while the role vocabulary converged with no template, and a check that hard-coded paths reported 8 of 18 repos as having no records when only 2 did. Propose a rename only when the repo has no written position on it; `lab_akatsuki_pipeline` decided against exactly this rename on 2026-07-03 and that decision stands. What repo-shape does enforce is that there is one, not several: a second directory holding the same roles is the defect to fix.

Take these only when the repo needs them. They are not part of the base layer, and placing them empty in a repo that has no such surface is clutter a later reader has to interpret:

- the human-facing view layer (4/13: `.ivy/` in ivy and lab_akatsuki_pipeline, `.lavish/` in MSprimary and TDF, same role either name): holds the regenerated HTML views in ivy's genres, logic views (`logic-*`, how it works now) and live decision briefings (`decision-*`, while a decision is open). repo-shape reserves and firewall-classifies the slot; ivy owns the content. Views are regenerable but committed rather than gitignored, an intentional exception because the view is a durable human surface, not disposable output.
- `narrative/` (2/13): the repo-local 5th role, a durable frozen append-only flow, plus the briefings ivy freezes at settle. The global doctrine already lists this among the roles a repo takes only when it needs one, so do not place it by default. Append-only evidence: versioned, never overwrite, never gitignore.
- `outputs/<unit>/` and any serving or delivery carve-out: 0/13. Nothing in this fleet has ever used the name, so reserve it only where a unit actually produces deliverables, and leave the internal shape until the unit settles. It was carried here as a canonical reservation on no adopters at all, which is what the adoption counts are for.

Do not place these (judgment-specific - outside the base layer): `contract/` `factlayer/` `gt/` `spike/` `review_server/` `eval/` `access/`. Fix the base; a judgment layer adds its own delta on top.

## What a repo adds on top of the base, by what it does

The base above is identical for every repo. Six kinds were read off this fleet on 2026-07-30 by what each repository actually holds (code file count at depth 2, plus which slots exist), not by picking types and sorting repos into them. Each kind adds a small delta and nothing else. Classify by asking what the repo does, never by its name.

- harness (agent-harness): `skills/` `scripts/` `tests/` `packages/`. It renders and installs into runtime surfaces, so its `_dev/` doubles as protected runtime state; that dual role is an exception this one repo earns and no other should copy.
- product with a daily human surface (ivy): the view workspace, `narrative/`, `scripts/`, `tests/`. Views are committed rather than gitignored because the surface is durable. This is the only kind that takes `narrative/` by default.
- tool (recall, xlsx-jsf, trawl): `tests/`, and a source layer only once it earns one. `trawl` runs 8 code files flat at the root and is correct that way. The README is the contract, because a tool's inputs and outputs are what other things depend on.
- client engagement carrying real data (lab_akatsuki_pipeline, MSprimary, TDF): a data root (`_data/` or `data/`), often a view workspace, and in the multi-module case a governance dir per module rather than one at the root. This is the only kind where the gen/source firewall is mandatory rather than advisable, because it is the only kind holding material that cannot be regenerated.
- reading (query-construction): a place for experiments, and nothing that duplicates a ledger owned elsewhere. When the records belong to another repo, place one pointer file, never a reading copy: a copy fell to 25 records against the owner's 72 without anything saying so.
- no code (pdftomd, personal-recommender): the base and nothing else, whether it is a carrier or a project still at the design stage. The entry file must say the tree is empty on purpose, because an empty tree with a name that implies code reads as a broken checkout.

Two limits on this list, both open. `tool` groups three repos whose only shared property is being small and contract-shaped; `recall` carries five corpora and is heavier than the other two, so the kind may be two. `client engagement` groups one multi-module repo with two single-module ones, and the per-module governance dir may be its own kind rather than a variation. Neither was tested; both were read off a single fleet by one author.

## Safe-move procedure
Per category, in order, never skipping:
1. Confirm clean tree, on a dedicated branch (not the default). One category per step.
2. `git mv` the files: preserves history, reversible. Never delete-and-recreate.
3. Hand the moved set to the ripple-check pass (ripple-check.md) over the moved paths: imports, config, scripts, test fixtures, docs, names, persisted paths must all follow; do not reimplement it.
4. Run the repo's own tests / type-check. Green before the next category.
5. Present the diff; land only on ratify. Any step red → revert the branch.

## Crystallize names by running, not on paper
The discipline (firewall, early-fix / defer-settle, safe-move steps) is repo-independent and solid. The names are no longer n=1: each carries its adoption across 13 owner-authored repos, counted 2026-07-30. That is a survey of what exists, not proof that what exists is right, and it cannot tell a good name from a habit. What it does settle is the opposite direction, which is where this document was wrong: a name with no adopters was being presented as canonical, and a directory with 10 of 13 (`_dev/`) was absent from the schema entirely while the global doctrine named `_dev/plan/` by path.

So the numbers demote and admit; they do not promote. Run the minimal cycle on a real repo (classify → propose → ratify → migrate one category → ripple-check pass → test pass) before treating any of it as fixed, and re-measure rather than trusting a count written here months ago.

## Composition
- claude-md: owns memory-layer content (CLAUDE.md, four-role governance, orientation map) and secret discipline. repo-shape owns the tree-shape schema and calls claude-md for that content. Do not duplicate either single source.
- the ripple-check pass (ripple-check.md): owns reference-following after each move; never reimplement it.
- ivy: owns the view content in both genres: logic (`logic-*`, how it works now) and decision (`decision-*` briefings, frozen to `narrative/` at settle). repo-shape fixes the firewall class of those slots where they exist; it never authors the views, and ivy defers slot placement back here. Both slots are take-only-when-needed rather than base layer, so in a repo with no view surface there is nothing here to place.
