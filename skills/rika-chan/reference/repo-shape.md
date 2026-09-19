<!-- repo-shape パス ── 散らかった tree を AI-native へ安全移行(git mv・可逆)。rika-chan の1パス手順。手順の真実はこの1箇所。 -->

# repo-shape

節: Scope gate / Order of the four questions / Two entrances / The universal layer / What a repo adds on top of the base / Safe-move procedure / Crystallize names by running / Unobserved

Fix an existing repo's mess by safely moving what is there one reversible step at a time, not by redesigning the tree on paper. Also lay the universal base into a new repo. Remedial - reshaping a real mess - is the primary case; do not let this drift into a greenfield scaffolder.

## Scope gate (check before anything else)
- git repo + clean working tree required: the safety model is git-mv + branch + revert. Not a git repo: point the owner at leak-check `reference/gitignore-allowlist.md` and stop. Dirty tree: have the owner commit or stash first; never reshape on top of uncommitted work.
- Decide and execute the move; do not author the content of the files moved. CLAUDE.md text, the four-role governance docs, and the secret discipline (.gitignore / .env.example) belong to claude-md: compose it, never duplicate it.
- The owner is the審級. Present every proposed tree and every migration as a diff to ratify before it lands. Never self-approve a move.

## Order of the four questions
Ask these in order before proposing a tree; each one decides a slot and the later ones do not override the earlier:
1. Does it hold real data? If yes the gen/source firewall is mandatory, in three classes. A source-versus-generated split silently destroys the third.
2. Is there a surface a human looks at daily? If yes place the view workspace, if no place nothing. An empty view slot is residue a later reader has to interpret.
3. Does this repo own the ledger it reads? If not, one pointer file, never a copy.
4. Does the mechanism that fills this slot still exist? Adoption count cannot answer this: a retired mechanism keeps its adopters until someone clears them.

## Two entrances
Both start by exploring: mandatory, never propose or lay a tree from assumptions. Read the existing tree, the current CLAUDE.md, the docs, and build config first; you cannot classify a mess or place base slots you have not seen. The settled tree always ends in a claude-md call: repo-shape moves the tree, then hands the result to claude-md to author the memory layer. Running repo-shape gets you claude-md: the owner does not invoke it separately.
- Remedial (primary): a repo with accumulated mess. Explore + classify what is there → propose a target tree → owner ratifies → migrate one category at a time → ripple-check pass → test → next category → once all categories land and the tree is settled, invoke claude-md to author CLAUDE.md + governance docs + the orientation map for the post-move tree.
- Preventive: an empty or day-0 repo. Lay the universal layer directly, no migration. Reserve unit-dependent slots empty → invoke claude-md to author the memory layer into the reserved slots.

## The universal layer (what repo-shape single-owns)
Fix only the unit-independent layer: names that do not depend on what the repo eventually judges or produces, so fixing them early causes no rework (G7 applied to directories). Reserve unit-dependent names as empty slots and defer their shape until the unit settles. A unit-independent slot is placed even when empty - an empty `docs/` or `tests/` is a correct end state, not a skip - and pre-existing artifacts that belong to a slot but sit flat at the repo root are consolidated into it as part of placement. "It already works flat" is not grounds to defer a universal slot. Two kinds of name are exempt from placement: the take-only-when-needed group below, which is placed when the repo has that surface and otherwise not at all, and unit-dependent names, which are reserved without placement.

Run `python3 fleet_survey.py` (same dir) for each name's adoption across the fleet; it measures membership and counts on the spot, so no number is carried here. A slot most of the fleet keeps is a convention; one at two adopters is a shape two repos happened to need. Place the first by default and the second only when the repo asks for it. A name with no adopters is visible as such instead of reading like law.

Treat these canonical names as the default a real run confirms or adjusts, not as frozen law:
- the entry file: `AGENTS.md` carries the body and `CLAUDE.md` is a symlink to it, so a second copy of the same instructions is structurally impossible rather than merely absent. Codex reads `AGENTS.md`, Claude Code reads `CLAUDE.md`, and both then reach the same bytes. Place it as `AGENTS.md` plus `ln -s AGENTS.md CLAUDE.md`; where a real `CLAUDE.md` already exists, `git mv` it to `AGENTS.md` and symlink, never rewrite its body into a template. Content owned by claude-md.
- `.gitignore` / `.env.example` / `.env`: secret discipline owned by claude-md; ensure the slots exist and are placed.
- the gen/source firewall: the discipline repo-shape adds that claude-md is thin on. A trichotomy by "can I rewrite or regenerate this":
  - immutable inputs: given from outside, never written by code (`_data/raw/`). Touch nothing here.
  - regenerable derivations: produced by code, reproducible, disposable, gitignored (`_data/processed/`, build artifacts, re-runnable machine outputs). Safe to delete; never in git.
  - append-only evidence: produced once by a run or a human and not reproducible: run logs, recorded model outputs compared across versions, human reviews / GT. Never overwrite, never gitignore away. A naive source/generated split silently destroys this class.
  Hand-authored mutable artifacts (prompts, rubric, contract) are source: they live in the source layer, versioned, not in the firewall.
- source layer: the repo's actual logic; name varies and the fleet splits between `src/`, `scripts/` and module dirs, so do not impose `src/`. Generated artifacts never co-mingle with it.
- `tests/`
- `_dev/` (the most adopted directory in the fleet): the in-progress working area, distinct from the governance dir because its contents are drafts rather than the record. `_dev/plan/` holds the settled `<topic>-design.md` / `<topic>-impl.md` pair and is named directly by the global doctrine; `_dev/archive/` freezes work when it settles. Do not place `_dev/grill/`: the intake that produced grill trees is retired in favour of superpowers as it ships, and the trees that exist sit in `_dev/archive/grill/`. A slot whose producer is gone is residue, not structure. Three repos also keep the four governance roles here, which is what makes `_dev/` a governance dir in those repos and not in the others: the role decides, never the name. Do not place it empty in a repo that has no drafts yet, and never gitignore it wholesale ── plan and grill docs are the reasoning a later session cannot reconstruct.
- exactly one governance dir holding `STATUS.md` / `TODO.md` / `decisions/` / `archive/`; structure owned by claude-md. The ROLE is canonical, the NAME is the repo's to choose, and the entry file must name where it is. `docs/` is the default for a repo with no existing convention, and `成果物/`「deliverables」 is a poor name for a new repo because it reads as output and collides with the `outputs/<unit>/` slot below. It is not grounds to rename an existing one: the name varies six ways across this fleet (`_dev/`, `docs/`, `成果物/`, `report/`, a nested `<module>/成果物/`, the repo root) while the role vocabulary converged with no template, so hard-coding a path is what produces false negatives, not the naming. Propose a rename only when the repo has no written position on it; `lab_akatsuki_pipeline` has ruled against exactly this rename, and a ruling in the repo wins. What repo-shape does enforce is that there is one, not several: a second directory holding the same roles is the defect to fix.

Take these only when the repo needs them. They are not part of the base layer, and placing them empty in a repo that has no such surface is clutter a later reader has to interpret:

- the human-facing view layer (`.ivy/`): holds the regenerated HTML views in ivy's genres, logic views (`logic-*`, how it works now) and live decision briefings (`decision-*`, while a decision is open). repo-shape reserves and firewall-classifies the slot; ivy owns the content. Views are regenerable but committed rather than gitignored, an intentional exception because the view is a durable human surface, not disposable output. `.lavish/` is the retired earlier spelling of this same slot, renamed 2026-07-09. Never place it; where it still exists the repo missed the rename, so the slot is residue to migrate rather than a second canonical name.  <!-- detect-ok: the date is the rename this line exists to record -->
- `narrative/`: a repo-local durable frozen append-only flow, plus the briefings ivy freezes at settle. Few adopters, so do not place it by default; take it only where a repo already keeps one. Append-only evidence: versioned, never overwrite, never gitignore.
- `outputs/<unit>/` and any serving or delivery carve-out: no adopters. Nothing in this fleet has ever used the name, so reserve it only where a unit actually produces deliverables, and leave the internal shape until the unit settles. A canonical reservation on no adopters at all is what the counts exist to make visible.

Do not place these (judgment-specific - outside the base layer): `contract/` `factlayer/` `gt/` `spike/` `review_server/` `eval/` `access/`. Fix the base; a judgment layer adds its own delta on top.

## What a repo adds on top of the base, by what it does

The base above is identical for every repo. Six kinds are read off this fleet by what each repository actually holds (code file count at depth 2, plus which slots exist), not by picking types and sorting repos into them. Each kind adds a small delta and nothing else. Classify by asking what the repo does, never by its name.

- harness (agent-harness): `skills/` `scripts/` `tests/` `packages/`. It renders and installs into runtime surfaces, so its `_dev/` doubles as protected runtime state; that dual role is an exception this one repo earns and no other should copy.
- product with a daily human surface (ivy): the view workspace, `narrative/`, `scripts/`, `tests/`. Views are committed rather than gitignored because the surface is durable. This is the only kind that takes `narrative/` by default.
- tool (xlsx-jsf, trawl): `tests/`, and a source layer only once it earns one. `trawl` runs 8 code files flat at the root and is correct that way. The README is the contract, because a tool's inputs and outputs are what other things depend on.
- client engagement carrying real data (lab_akatsuki_pipeline, MSprimary, TDF): a data root (`_data/` or `data/`), often a view workspace, and in the multi-module case a governance dir per module rather than one at the root. This is the only kind where the gen/source firewall is mandatory rather than advisable, because it is the only kind holding material that cannot be regenerated.
- reading (no current adopter; read off query-construction, since gone): a place for experiments, and nothing that duplicates a ledger owned elsewhere. When the records belong to another repo, place one pointer file, never a reading copy: a copy fell to 25 records against the owner's 72 without anything saying so.
- no code (no current adopter; pdftomd held this shape until d-ah-20260920-005 removed it, personal-recommender is gone): the base and nothing else, whether it is a carrier or a project still at the design stage. The entry file must say the tree is empty on purpose, because an empty tree with a name that implies code reads as a broken checkout.

A kind with no current adopter keeps its rule. The example names the repository the kind was read off, which is evidence of where the rule came from and not a claim that the kind is still occupied; a repository can be deleted long after the rule it taught has become general. Clear a stale example, never the rule it illustrates, and never infer from an empty example that the shape is forbidden.

Two limits on this list, both open. `tool` grouped three repos whose only shared property is being small and contract-shaped, and the one that strained it (`recall`, five corpora, heavier than the other two) was retired on 2026-09-20, so the kind reads tighter now than it was tested at. `client engagement` groups one multi-module repo with two single-module ones, and the per-module governance dir may be its own kind rather than a variation. Neither was tested; both were read off a single fleet by one author.

## Safe-move procedure
Per category, in order, never skipping:
1. Confirm clean tree, on a dedicated branch (not the default). One category per step.
2. `git mv` the files: preserves history, reversible. Never delete-and-recreate.
3. Hand the moved set to the ripple-check pass (ripple-check.md) over the moved paths: imports, config, scripts, test fixtures, docs, names, persisted paths must all follow; do not reimplement it.
4. Run the repo's own tests / type-check. Green before the next category.
5. Present the diff; land only on ratify. Any step red → revert the branch.

## Crystallize names by running, not on paper
The discipline (firewall, early-fix / defer-settle, safe-move steps) is repo-independent and solid. The survey behind each name is a survey of what exists, not proof that what exists is right, and it cannot tell a good name from a habit. It settles only the opposite direction: a name with no adopters cannot pass as canonical, and a directory most of the fleet keeps cannot be missing from the schema.

So the numbers demote and admit; they do not promote. Run the minimal cycle on a real repo (classify → propose → ratify → migrate one category → ripple-check pass → test pass) before treating any of it as fixed.

## Unobserved (the pass's 未観測 count)
Report a count with its breakdown, zero included. What it counts here:
- A file or directory the classification could not place: it belongs to no proposed slot and no reason to leave it flat was established.
- A slot whose deciding question could not be answered, in particular question 4: whether the mechanism that fills the slot still exists, which adoption count cannot answer.

## Composition
- claude-md: owns memory-layer content (CLAUDE.md, four-role governance, orientation map) and secret discipline. repo-shape owns the tree-shape schema and calls claude-md for that content. Do not duplicate either single source.
- the ripple-check pass (ripple-check.md): owns reference-following after each move; never reimplement it.
- ivy: owns the view content in both genres: logic (`logic-*`, how it works now) and decision (`decision-*` briefings, frozen to `narrative/` at settle). repo-shape fixes the firewall class of those slots where they exist; it never authors the views, and ivy defers slot placement back here. Both slots are take-only-when-needed rather than base layer, so in a repo with no view surface there is nothing here to place.

## Six-role detection

Mechanical detection of the six governance roles lives here, not in doc-sync and not in SKILL.md. The walker is `check_six_roles.py` beside this file. Surface every finding; do not auto-delete owner-authored lines. Unadopted knowledge or rulings is success (`unadopted`), not inability. A detection error or inability fails the rika-chan run (BLOCKED); do not fold it into UNKNOWN.

JSON `kind` mapping (the checker emits these Japanese strings; it must not copy the English heading suffixes into JSON):

- rule-break = 規則違反
- stale = 陳腐化
- unneeded = 不要

Adoption of knowledge / rulings is read off the entry doc: `AGENTS.md` if it is a regular file, else `CLAUDE.md`. Neither present is not inability: knowledge and rulings report `unadopted`, the four core roles still `ran`. The layer is adopted when the entry body names `knowledge.md` / `owner-rulings.md` / `rulings.md` and also says `always-read` or `必読`. A file on disk without that entry-doc claim is unadopted.

Stale classes that consult history use `git -C <repo> log` on the named path. An empty log is `class` = `履歴なし` (that Japanese literal). Silence is not freshness.

### TODO rule-break
An Active or Deferred bullet is a rule-break when it is not work this repo can start. Classes (one finding per line): freeze ritual, other-session or other-repo work, done-elsewhere pointer, won't-do, Active that says do not start, Deferred whose trigger is waiting for the owner to ratify a default the pass itself should enact or BLOCK on. The class list is `harness/global/reference/doc-governance-detail.md` section "what is not TODO". Quote the line; a line containing `Until the other session's exsource lane is not live` is class `other-session`.

### TODO stale
An Active bullet that is already complete: leading `済`, markdown `[x]`, or otherwise checked-off. Title for matching is the bullet with leading `- ` and optional `P[0-2]: ` stripped, then the first 20 unicode characters. Stale when `git -C <repo> log -S '<title>' -1 --format=%cI -- <decisions-path>` is newer than `git -C <repo> log -L <line>,<line>:<TODO-path> -1 --format=%cI`, or when the line itself declares completion.

### TODO unneeded
A won't-do still sitting on TODO (won't-do belongs in decisions only; grep the ledger, do not keep an index here). Duplicate Active or Deferred bullets that share the same title after the strip used for stale matching.

### STATUS rule-break
The STATUS body is not a snapshot: it narrates how the repo got here rather than what is true now (doc-sync.md "What is true now, not how it got there"; this is not a Japanese-past-tense detector). Or STATUS asserts a state that contradicts TODO (STATUS↔TODO contradiction).

### STATUS stale
`git -C <repo> log -1 --format=%cI -- <STATUS>` is older than the same repo's latest decisions `%cI`. When that git log is empty, `class` is the Japanese literal `履歴なし`. Silence is not freshness; a gitignored STATUS with no history is this class, not current.

### STATUS unneeded
The owning repo has two STATUS-role files. Finding `path` is the latter, `line` is 1, `quote` is that path.

### decisions rule-break
A past entry was rewritten: detect with `git -C <repo> log -p -1 -- <decisions-path>` and `git -C <repo> diff -- <decisions-path>` (working tree; do not use C0). On the unit form also: an append to frozen prose, a nested relation inside a unit, or a required field left empty rather than `UNKNOWN`.

### decisions stale
A superseded unit, or a later entry that negates an earlier proposition, is still asserted by TODO or STATUS. History check: `git -C <repo> log -1 --format=%cI -- <successor>`.

### decisions unneeded
An unsettled question (draft) is sitting in decisions. Decisions record only a judgment reached; an open question stays in the design doc, not the ledger.

### archive rule-break
A rewrite under archive: `git -C <repo> diff -- <archive>` and `git -C <repo> log -p -1 -- <archive>`. Archive is frozen history; in-place edits are the defect.

### archive stale
Live TODO or STATUS cites archive prose as the current state. History check: `git -C <repo> log -1 --format=%cI` on the cited file.

### archive unneeded
A second archive inside the owning repo holds the same four roles. Finding `path` is the latter, `line` is 1, `quote` is that path. An empty archive is not a violation.

### knowledge rule-break
When adopted: a bullet with no provenance pointer into decisions, a file over its cap, or a dated entry appended instead of a merged topic line. When not adopted, role status is `unadopted` and these classes do not run.

### knowledge stale
When adopted: a durable fact that landed in decisions inside the scope has no pointer from knowledge. Scope is `git -C <repo> log -1 -p -- <decisions-paths>` and `git -C <repo> diff HEAD -- <decisions-paths>` (this call is before C0, so HEAD plus working tree).

### knowledge unneeded
When adopted: the owner's standing will is living in knowledge. Will belongs in rulings; facts belong here.

### rulings rule-break
Same structural rules as knowledge: pointerless bullet, file over its cap, dated append instead of a merged topic line. When not adopted, status is `unadopted` and these classes do not run.

### rulings stale
When adopted: the owner's standing will exists only in decisions and is missing from rulings. History check: that decisions file's `%cI`.

### rulings unneeded
When adopted: a durable fact is living in rulings. Facts belong in knowledge; will belongs here.
