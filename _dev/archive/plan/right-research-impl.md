# right-research Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Per the owner's global CLAUDE.md, every subagent dispatched for this plan MUST be pinned to model opus or sonnet, never a Fable agent.

Goal: Build the right-research skill: an instruction-only front-door router that maps a vague "I want to know something" want onto the right installed information skill, always proposing before firing, plus the housekeeping the design surfaced (missing hn-pulse registry entry; complete deletion of the deep-strict and catchup skills per owner rulings 2026-07-23).

Architecture: One SKILL.md, no scripts, no state. The routing table is the installed skills' own frontmatter descriptions, read at run time, so the router needs zero edits when skills come and go. The only static routing content is one line (a specific single-answer question goes to WebSearch). Confirmation is mandatory: propose one route with reason, artifact, and rough cost; fire only after the owner's OK.

Tech stack: Markdown only. Verification via grep assertions and `harnessctl.py` install; no pytest (nothing executable ships).

Spec: `_dev/plan/right-research-design.md` (owner-approved 2026-07-23).

## Global constraints

- OWNER RULINGS (verbatim, binding): scope is 情報系全部; ambiguity handling is 必ず確認 (propose and wait for OK every run, no auto-fire); non-skill routes are WebSearch ONLY; recall is out of scope (owner: 「recallは別ですこれ違います」); deep-strict is deleted completely (owner: 「deepstrictは完全削除でOK」); catchup is deleted completely (owner: 「も削除でOK.全然使っていないので。」); skill name is right-research.
- The router never intervenes when the owner names a skill (`/arxiv`, "gh-seek で"). The express lane stays untouched; no other skill's SKILL.md is edited by this plan except where deep-strict deletion leaves a dangling reference.
- Misroute repair happens in the target skill's description, never as a per-case rule inside the router. The router SKILL.md must state this.
- Model-facing docs (SKILL.md) in English. House style: no `**` bold, no em-dash (use hyphen, colon, or ──). Human-facing example blocks inside SKILL.md may be Japanese (the proposal the owner reads is Japanese).
- Skill source lives in `skills/right-research/`; it needs a `registry.toml` entry with `targets = ["claude", "codex"]`; runtime install is `python3 scripts/harnessctl.py --machine mac-main install` run from the repo root.
- Working dir for all commands: `~/harness/agent-harness`.
- Commits: pathspec-only (`git add <paths>`, never `git add -A`), `./scripts/leak_scan.sh --staged` before every commit, message style `right-research: <what>` in English, ending with `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.
- `_dev/` paths are gitignored (repo-level `/_dev/` and `/skills/*/_dev/`); decisions ledger entries are written but never committed.

---

## Task 1: the skill (SKILL.md + registry + install)

Files:
- Create: `skills/right-research/SKILL.md`
- Create: `skills/right-research/_dev/decisions.md` (gitignored, written anyway: founding entry)
- Modify: `registry.toml` (add `[skills.right-research]`; also repair the missing `[skills.hn-pulse]` entry, an omission from the hn-pulse build earlier on 2026-07-23 that left it installed by hand-made symlink only)

Interfaces:
- Produces: installed skill `right-research` reachable at `~/.claude/skills/right-research/SKILL.md`; registry entries `skills.right-research` and `skills.hn-pulse`.
- Consumes: nothing from other tasks.

- [ ] Step 1: write `skills/right-research/SKILL.md` with exactly this content

````markdown
---
name: right-research
description: >-
  The front door for "I want to know something" -- routes a vague research want to the right information skill so the owner never has to remember a skill's name. The routing table is the installed skills' own frontmatter descriptions, read fresh at run time, so new skills join with zero router edits. Every run is propose, confirm, dispatch: exactly one route with a one-line reason, the artifact it returns, and a rough cost, fired only after the owner answers OK -- never before. A combined want (papers AND repos) becomes one ordered multi-skill proposal confirmed once. Fires on sourceless information wants: "調べて", "探して", "これ何", "最近何が話題", "〜の動向", "何かいいのある?". Never intervenes when a skill is named (/arxiv, "gh-seek で") -- the express lane stays untouched. Not for maintenance, conversion, or workflow requests; not a search engine itself.
---

# right-research

A router, not a source: it decides WHERE a vague information want should go and asks the owner before going there. No scripts, no state, nothing to maintain except the single static line below. The design and the owner rulings behind it live in `_dev/plan/right-research-design.md` (agent-harness repo).

## Run steps

1. Build the live inventory: read the frontmatter `description` of every installed skill (`~/.claude/skills/*/SKILL.md`). One command is enough:

   ```bash
   for f in ~/.claude/skills/*/SKILL.md; do echo "== $(basename $(dirname $f))"; sed -n '/^description:/,/^---/p' "$f" | head -20; done
   ```

   A skill whose file cannot be read simply drops out of the candidate set; append one line to the proposal noting it dropped. The router never crashes on a bad inventory.
2. Keep only information skills: a candidate qualifies when its deliverable answers "know something" -- a report, feed, digest, paper set, model list, news ledger. Maintenance, conversion, and workflow skills (rika-chan, leak-check, xlsx-router, work-report, ...) never qualify, whatever their description matches.
3. The one static route: a specific single-answer question ("what version is X at", "when did Y ship") goes to WebSearch, no skill. This line is the router's entire hand-written routing table; do not grow it.
4. Match the want against the descriptions and pick ONE route. Judgment lives in the descriptions' triggers and anti-triggers, not here; if the pick feels wrong, the permanent fix is editing that skill's description, never adding a rule to this file (a rule pile here decays into a hand-maintained routing table, the design's rejected alternative B).
5. Present the proposal and STOP. The block the owner sees (Japanese, one block, every run):

   > 振分け案: arxiv ── 論文の網羅が本命のため。返るもの: triage 済み recs + report。所要 ~20 分。
   > これでいい? (別案: gh-seek ── 実装 repo が欲しいなら)

   The 別案 line appears only when genuinely torn. A combined want ("X の論文も repo も") is proposed as one ordered sequence ("arxiv → gh-seek の順で 2 本") and confirmed with a single OK. No match: say so honestly and offer WebSearch; never force a fit.
6. On OK (and only then): invoke the chosen skill via the Skill tool, or run the WebSearch. An owner reply that adjusts the route ("いや repo だけでいい") is a new proposal round, not a license to fire the adjusted route unconfirmed.

## Anti-triggers

A named skill or an explicit `/command` is the express lane -- stay silent. A want that is not "know something" (fix, convert, schedule, report) is not routed here. recall (past-conversation memory) is a different faculty and is never proposed by this router (owner ruling 2026-07-23).
````

- [ ] Step 2: verify the file passes the style and content gates

Run: `cd ~/harness/agent-harness && grep -c '^name: right-research$' skills/right-research/SKILL.md; grep -c 'WebSearch' skills/right-research/SKILL.md; grep -c '\*\*' skills/right-research/SKILL.md; grep -c '—' skills/right-research/SKILL.md`

Expected: first grep prints `1`; second prints a number >= 2; third prints `0` (no bold); fourth prints `0` (no em-dash; the pattern is the literal U+2014 character, BSD grep has no -P). Note the third and fourth greps exit non-zero when printing 0 -- that is the passing outcome, do not "fix" the exit code.

- [ ] Step 3: write the founding decisions entry

Create `skills/right-research/_dev/decisions.md`:

```markdown
# decisions -- right-research

## 2026-07-23 founding: router over remembering names

Owner pain: 「名前を覚えていたくない」. Rulings: scope 情報系全部; 必ず確認 (propose
then wait for OK, auto-fire declined); non-skill routes WebSearch only; recall out of
scope (「recallは別ですこれ違います」); deep-strict deleted outright
(「deepstrictは完全削除でOK」); name right-research (owner's own pick).

Chosen design: instruction-only SKILL.md whose routing table is the installed skills'
live frontmatter descriptions. Rejected: hand-written decision table (drifts, needs
rika-chan sync rules); CLAUDE.md routing section (no home for the confirm gate).
Misroute doctrine: fix the target skill's description, never accumulate rules in the
router. Full design: _dev/plan/right-research-design.md (repo root _dev, gitignored).
```

- [ ] Step 4: add the registry entries

In `registry.toml`, insert alphabetically (hn-pulse after `[skills.history-rewrite]`'s block or wherever h-alphabetical order places it among existing entries; right-research after `[skills.recall]` if present, else in alphabetical position):

```toml
[skills.hn-pulse]
source = "skills/hn-pulse"
targets = ["claude", "codex"]

[skills.right-research]
source = "skills/right-research"
targets = ["claude", "codex"]
```

- [ ] Step 5: install and verify both runtimes

Run: `python3 scripts/harnessctl.py --machine mac-main install`
Expected: exit 0; output mentions installing/linking right-research (and hn-pulse now managed, not hand-linked).

Run: `ls -la ~/.claude/skills/right-research ~/.agents/skills/right-research ~/.claude/skills/hn-pulse | grep -c 'agent-harness/skills'`
Expected: `3` (all three are symlinks into the repo).

- [ ] Step 6: commit

```bash
cd ~/harness/agent-harness
git add skills/right-research/SKILL.md registry.toml
./scripts/leak_scan.sh --staged
git commit -m "right-research: front-door router for information skills

Instruction-only SKILL.md; routing table is the installed skills' live
frontmatter descriptions; mandatory propose-confirm-dispatch. Also adds
the hn-pulse registry entry omitted at its build this morning.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

Expected: leak scan clean; commit succeeds.

## Task 2: delete deep-strict and catchup completely (owner rulings)

Owner rulings 2026-07-23: deep-strict 「完全削除でOK」; catchup 「も削除でOK.全然使っていないので。」.

Files:
- Delete: `skills/deep-strict/` and `skills/catchup/` (entire directories, `git rm -r`)
- Delete: `harness/agents/claude/catchup.md`, `harness/agents/codex/catchup.toml` (catchup's agent definitions; deep-strict has none)
- Modify: `registry.toml` (remove the `[skills.deep-strict]` and `[skills.catchup]` blocks)
- Delete: runtime remnants `~/.claude/skills/{deep-strict,catchup}`, `~/.agents/skills/{deep-strict,catchup}`, `~/.claude/agents/catchup.md` (if harnessctl does not prune them)
- Modify: any file a ripple grep finds referencing either skill, EXCEPT `docs/decisions/` and `_dev/` (append-only ledgers and historical plans stay untouched; known hits there: 2026-07-23-ade-firstmate-adoption.md, 2026-07-18-zeitgeist-retirement.md, 2026-07-18-zeitgeist-restoration.md)

Interfaces:
- Consumes: nothing from Task 1 (order matters only for commit hygiene).
- Produces: a repo and runtime with zero deep-strict or catchup remnants outside historical ledgers.

- [ ] Step 1: map every reference before deleting

Run: `cd ~/harness/agent-harness && grep -rn 'deep-strict\|deep_strict\|catchup' --include='*.md' --include='*.toml' --include='*.py' . | grep -v '^./skills/deep-strict/' | grep -v '^./skills/catchup/' | grep -v '^./_dev/' | grep -v '/_dev/' | grep -v '^./docs/decisions/'`

Expected: the two `registry.toml` blocks and the two `harness/agents/` definition files; possibly a stray mention in another skill's SKILL.md or docs. Record the full list in the task report.

- [ ] Step 2: delete the skills, agent definitions, and registry entries

```bash
cd ~/harness/agent-harness
git rm -r skills/deep-strict skills/catchup
git rm harness/agents/claude/catchup.md harness/agents/codex/catchup.toml
```

Then edit `registry.toml` removing exactly these two blocks:

```toml
[skills.deep-strict]
source = "skills/deep-strict"
targets = ["claude", "codex"]
```

```toml
[skills.catchup]
source = "skills/catchup"
targets = ["claude", "codex"]
```

- [ ] Step 3: fix the remaining references found in Step 1

For each hit outside `docs/decisions/` and `_dev/`: if it is a routing/anti-trigger mention pointing users at deep-strict or catchup, reword to WebSearch (or drop the clause); if it is a tracked doc line listing the skill, remove the line. Show each edit in the task report.

- [ ] Step 4: remove runtime remnants and re-install

```bash
python3 scripts/harnessctl.py --machine mac-main install
for n in deep-strict catchup; do
  [ -L ~/.claude/skills/$n ] && rm ~/.claude/skills/$n
  [ -L ~/.agents/skills/$n ] && rm ~/.agents/skills/$n
done
[ -e ~/.claude/agents/catchup.md ] && rm ~/.claude/agents/catchup.md
ls ~/.claude/skills/ ~/.agents/skills/ 2>/dev/null | grep -c 'deep-strict\|catchup'; ls ~/.claude/agents/ | grep -c catchup
```

Expected: both final greps print `0` (exit non-zero -- passing). The guards make each removal a no-op if harnessctl already pruned it.

- [ ] Step 5: verify nothing tracked still references them

Run: `git grep -n 'deep-strict\|catchup' -- ':!_dev' ':!docs/decisions'`
Expected: no output (exit 1).

- [ ] Step 6: commit

```bash
git add -u skills/deep-strict skills/catchup harness/agents registry.toml
git add -u <any files edited in Step 3>
./scripts/leak_scan.sh --staged
git commit -m "right-research: delete deep-strict and catchup skills (owner ruling 2026-07-23)

deep-strict is superseded by right-research routing straight to
WebSearch; catchup was unused (owner: never uses it). Registry entries,
catchup agent definitions, and runtime remnants removed.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>"
```

Expected: leak scan clean; commit succeeds.

## Task 3: live acceptance (controller-run, owner present)

Files: none (no code; this task is performed in the interactive session, not dispatched to a subagent).

Interfaces:
- Consumes: installed `right-research` skill from Task 1.

- [ ] Step 1: fire three sample wants through the router in-session and check the contract on each: (a) 「最近の agent 系で何か面白いのある?」 expecting a proposal naming one of gh-pulse / hn-pulse / arxiv with reason+artifact+cost and a wait; (b) a specific question 「Python 3.13 っていつ出た?」 expecting the WebSearch static route proposed, not a skill; (c) a named-skill utterance 「/arxiv で X 調べて」 expecting the router to stay silent (express lane).
- [ ] Step 2: confirm no dispatch happened before an OK in (a) and (b), and that answering OK actually fires the proposed route.
- [ ] Step 3: report the three transcripts to the owner; a misroute here is fixed in the routed skill's description (per doctrine), re-tested, and noted in `skills/right-research/_dev/decisions.md`.

## Self-review record

Spec coverage: 入口/自然発火+急行線 -> SKILL.md description + anti-triggers (Task 1 Step 1); 動的 inventory + 読取失敗の degradation -> run step 1; 情報系限定 -> run step 2; 静的 WebSearch 1 行 -> run step 3; 必ず確認/複合 want/該当なし -> run steps 5-6; 誤振分けは description 側 -> run step 4 + acceptance Step 3; recall 対象外/deep-strict 削除 -> anti-triggers + Task 2; 保守とテスト(実走検収) -> Task 3. No spec line without a home. Placeholder scan: none (the one intentional openness, alphabetical insert position in registry.toml, names its rule). Type consistency: n/a (no code); names `right-research`, `skills.hn-pulse` consistent across tasks.
