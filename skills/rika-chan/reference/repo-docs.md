<!-- repo-docs パス ── repo の四役 doc・orientation・secret discipline の著述/整備。rika-chan の1パス手順。手順の真実はこの1箇所。 -->

Set up and maintain a repo's durable working documentation. Two responsibilities, both method-not-boilerplate: (1) maintain working-doc governance, (2) maintain orientation and secret discipline. The user owns every result: propose and let them edit, never overwrite without a diff. Output style and forward voice follow skill-shape.md, which owns them; apply that standard to every doc this pass authors, and run `sh detect.sh` over what changed.

## 1. Working-doc governance: scaffold the four roles (per global guidance; do not redefine them here)
Create them under the repo's one governance dir, whose name is the repo's own (akatsuki: `成果物/`; ivy and xlsx-jsf: `_dev/`; MSprimary: `report/`; query-construction: the repo root). Ask the repo where its records are rather than assuming a path, and if it has none, repo-shape places the slot. Do not duplicate the governance definitions that live in global CLAUDE.md: enact them.
- TODO.md: future queue, single source of what's next. Two states: Active (P0–P2) / Deferred (each names its unblock trigger). One line per item; rationale lives in decisions. Delete when done. Adopt it aggressively from day 1.
- STATUS.md: current snapshot, rewritten each session, short.
- decisions/: append-only ADR ledger; split by topic once large (one file per module + a cross-cutting bucket + a README index). Never rewrite past entries.
- archive/: frozen history, reference only.
Completed work moves TODO → decisions (not left checked-off). "Won't do" is recorded in decisions only and removed from TODO.
A repo may additionally adopt the must-read-minimum state layer (knowledge = durable facts, rulings = the owner's standing will; global guidance and `~/harness/agent-harness/harness/global/reference/governance-always-loaded.md`). It is adopted only when a concrete startup mechanism loads the named files and any write gate enforces their contract. File presence alone is not adoption. Do not scaffold it uninvited.

## 2. Orientation map + .gitignore
- Author orientation, not a tree dump: the load-bearing directories, the design intent that survives refactors (domain logic lives in X; do not edit `generated/`), and the spots a fresh session first gets lost. Write invariants, not the current tree: a stale map misleads and live layout is discoverable by exploring. Leave repository overviews out.
- Own the `.gitignore`: secrets and data never get committed (`.env`, raw data dirs, per-unit outputs, snapshots, answer DBs). Commit a `.env.example` template instead of `.env`.

## How to do it
1. Explore the repo first: build config, entry points, key files, README and governance docs. Do not write from assumptions. If exploration shows the tree itself needs reshaping (files in the wrong place, no gen/source firewall, missing base slots), that is repo-shape: run it first to fix and settle the tree, then write the map. Documenting a messy tree just records the mess.
2. Draft only the repo-specific layer, in the user's voice, concise.
3. For each line ask: does this change what the next session does? If not, cut it.
4. Propose; show the diff for anything existing; let the user edit.

## Hygiene over time
Memory rots by accretion. Run five read-only drift sweeps, each producing a candidate list you then grep and read before acting:
1. Dead-path references: cross-check every path the README and governance docs name against the tree and recent history (`git log --diff-filter=D` / `--diff-filter=R`, `git ls-files`). Classify each three ways: exists at the named path (fine), exists elsewhere (moved, so the reference is stale not dead, name the new prefix), or missing entirely.
2. Broken links: every `@import` target and relative doc link must resolve to a real file.
3. Stack drift: the declared stack and generated-file notes against the real manifest (package.json / pyproject / scripts); a declared dependency the manifest no longer carries is a candidate.
4. Command ground-truth: verify every named command against its source of truth (package.json scripts, Makefile targets, or the ecosystem's project file); a command no target defines is a candidate.
5. Placement drift: inspect model-facing repo files and surface instructions that should move to global guidance, ordinary docs, an on-demand skill, or a deterministic mechanism.
Then the accretion sweep: fold duplicates, move history into decisions/archive, cut lines that no longer change behavior, and surface contradicting pairs (the model silently picks one side of a contradiction). Shorter and current beats long and comprehensive. The ~200-line aim stays a signal-density judgment, advice not a mechanical cap.

## Unobserved (the pass's 未観測 count)
Report a count with its breakdown, zero included, alongside the five drift sweeps. What it counts here:
- A sweep that could not run to a reading: no manifest to check a command against, no README to compare, a history query that returned nothing usable.
- A named path that resolved neither to the tree nor to a rename in history, so it was classified into none of the three buckets.
- A contradicting pair that was found but whose current side could not be established.
The sweeps above already produce candidate lists; this count is for what the sweeps could not look at, not for what they found and surfaced.

## Composition
- repo-shape owns the tree shape and is the main entrance for foundation work; it composes this pass to author ordinary documentation into the slots it reserves. When the tree is already sound, run standalone; when it needs moving, enter via repo-shape first (it calls back here). Do not duplicate the tree-shape schema.
