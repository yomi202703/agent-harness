<!-- claude-md パス ── repo メモリ層(入口ファイル AGENTS.md・四役 doc・orientation)の著述/整備。rika-chan の1パス手順。手順の真実はこの1箇所。 -->

Set up and maintain a repo's memory layer. Three responsibilities, all method-not-boilerplate: (1) the entry file, (2) the working-doc governance, (3) the orientation map. The user owns every result: propose and let them edit, never overwrite without a diff. Output style: no `**` emphasis and no em-dash (—); use `#`/`-` structure and plain hyphen/colon. Apply the same forward-voice discipline skill-shape uses on SKILL.md: strip dates and history/changelog voice from the standing rules (the model needs the current rule, not when it was set).

## 1. The entry file: two layers, do not duplicate
- Global `~/.claude/CLAUDE.md`: cross-repo constants (output style, doc governance, prompt rules, do-it-yourself bias). Loads everywhere. Assume it is already loaded.
- Repo entry file: `AGENTS.md` holds the body and `CLAUDE.md` is a symlink to it (repo-shape places the pair). Author `AGENTS.md`; never replace the symlink with a second real file, which is the duplication the pair exists to prevent. Only what is specific to this repo goes in it. Do not repeat global rules; if a repo rule overrides a global one, say so explicitly.
- It must name where this repo keeps its governance records, because the location varies by repo and is the one thing a cold-context agent cannot guess.
- Belongs in the repo file: build/test/run commands that work here; local conventions a newcomer gets wrong (new logic goes in X not Y); non-obvious gotchas (required env, generated files, things that look editable but are not); and just enough orientation to stop a fresh session getting lost: the one or two load-bearing directories and what not to touch.
- The test for every line: would it still be true after a refactor moves files around? If it only describes current structure, it does not belong: the agent discovers that by exploring.
- Budget: aim under ~200 lines; adherence falls roughly linearly as rules grow, so the high-signal band is far lower. Overflow routes by scope, not by import: domain rules go to path-scoped rules (`.claude/rules/` with `paths:` frontmatter, loaded on match) or a nested CLAUDE.md in the module dir; `@import` reorganizes but still loads at startup, so it reduces nothing.
- Rule form: positive and concrete. Name the command or convention to use, not the vice to avoid: "use named exports" beats "don't use default exports"; "run `npm test` before commit" beats "test your changes". A negation activates the pattern it forbids.
- A rule the agent keeps breaking (≈3 violations) gets no more emphasis: it leaves prose for deterministic enforcement (a hook, a permission rule, a lint). The entry file is context, not enforcement.
- Keep out: anything in the global file; a full directory tree / file inventory (discoverable, and it rots every refactor); a declared tech stack the manifest already carries (inferable, not worth the tokens); dated progress / "we recently did X" (→ commits or decisions); long rationale (one line of why is fine); restating the README or code.

## 2. Working-doc governance: scaffold the four roles (per global CLAUDE.md; do not redefine them here)
Create them under the repo's one governance dir, whose name is the repo's own (akatsuki: `成果物/`; ivy and xlsx-jsf: `_dev/`; MSprimary: `report/`; query-construction: the repo root). Ask the repo where its records are rather than assuming a path, and if it has none, repo-shape places the slot. Do not duplicate the governance definitions that live in global CLAUDE.md: enact them.
- TODO.md: future queue, single source of what's next. Two states: Active (P0–P2) / Deferred (each names its unblock trigger). One line per item; rationale lives in decisions. Delete when done. Adopt it aggressively from day 1.
- STATUS.md: current snapshot, rewritten each session, short.
- decisions/: append-only ADR ledger; split by topic once large (one file per module + a cross-cutting bucket + a README index). Never rewrite past entries.
- archive/: frozen history, reference only.
Completed work moves TODO → decisions (not left checked-off). "Won't do" is recorded in decisions only and removed from TODO.
A repo may additionally adopt the must-read-minimum state layer (knowledge = durable facts, rulings = the owner's standing will; global CLAUDE.md and `harness/global/reference/doc-governance-detail.md`). Adoption is read off the repo's entry doc and is the owner's call: do not scaffold it uninvited. Where adopted, the entry doc's startup section must name the state files and any write gate, and the entry doc points at them instead of restating their content.

## 3. Orientation map + .gitignore
- Author orientation, not a tree dump: the load-bearing directories, the design intent that survives refactors (domain logic lives in X; do not edit `generated/`), and the spots a fresh session first gets lost. Write invariants, not the current tree: a stale map misleads and live layout is discoverable by exploring. Leave repository overviews out.
- Own the `.gitignore`: secrets and data never get committed (`.env`, raw data dirs, per-unit outputs, snapshots, answer DBs). Commit a `.env.example` template instead of `.env`.

## How to do it
1. Explore the repo first: build config, entry points, key files, the existing entry file and docs. Do not write from assumptions. If exploration shows the tree itself needs reshaping (files in the wrong place, no gen/source firewall, missing base slots), that is repo-shape: run it first to fix and settle the tree, then write the map. Documenting a messy tree just records the mess.
2. Draft only the repo-specific layer, in the user's voice, concise.
3. For each line ask: does this change what the next session does? If not, cut it.
4. Propose; show the diff for anything existing; let the user edit.

## Hygiene over time
Memory rots by accretion. Run five read-only drift sweeps, each producing a candidate list you then grep and read before acting:
1. Dead-path references: cross-check every path the entry file and the docs name against the tree and recent history (`git log --diff-filter=D` / `--diff-filter=R`, `git ls-files`). Classify each three ways: exists at the named path (fine), exists elsewhere (moved, so the reference is stale not dead, name the new prefix), or missing entirely.
2. Broken links: every `@import` target and relative doc link must resolve to a real file.
3. Stack drift: the declared stack and generated-file notes against the real manifest (package.json / pyproject / scripts); a declared dependency the manifest no longer carries is a candidate.
4. Command ground-truth: verify every named command against its source of truth (package.json scripts, Makefile targets, or the ecosystem's project file); a command no target defines is a candidate.
5. README duplication: `sh detect.sh --jaccard CLAUDE.md README.md` (in reference/); a word-Jaccard over ~0.40 is a candidate for the keep-out rule below (restating the README).
Then the accretion sweep: fold duplicates, move history into decisions/archive, cut lines that no longer change behavior, and surface contradicting pairs (the model silently picks one side of a contradiction). Shorter and current beats long and comprehensive. The ~200-line aim stays a signal-density judgment, advice not a mechanical cap.

## Unobserved (the pass's 未観測 count)
Report a count with its breakdown, zero included, alongside the five drift sweeps. What it counts here:
- A sweep that could not run to a reading: no manifest to check a command against, no README to compare, a history query that returned nothing usable.
- A named path that resolved neither to the tree nor to a rename in history, so it was classified into none of the three buckets.
- A contradicting pair that was found but whose current side could not be established.
The sweeps above already produce candidate lists; this count is for what the sweeps could not look at, not for what they found and surfaced.

## Composition
- repo-shape owns the tree shape and is the main entrance for foundation work; it composes this skill to author content into the slots it reserves. This skill owns the memory-layer content only. When the tree is already sound, run standalone; when it needs moving, enter via repo-shape first (it calls back here). Do not duplicate the tree-shape schema.
