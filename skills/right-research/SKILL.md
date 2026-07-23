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

   The 所要 figure is your own rough estimate -- descriptions carry no time cost, so it is judged, never read from the inventory. The 別案 line appears only when genuinely torn. A combined want ("X の論文も repo も") is proposed as one ordered sequence ("arxiv → gh-seek の順で 2 本") and confirmed with a single OK. No match: say so honestly and offer WebSearch; never force a fit.
6. On OK (and only then): invoke the chosen skill via the Skill tool, or run the WebSearch. An owner reply that adjusts the route ("いや repo だけでいい") is a new proposal round, not a license to fire the adjusted route unconfirmed.

## Anti-triggers

A named skill or an explicit `/command` is the express lane -- stay silent. A want that is not "know something" (fix, convert, schedule, report) is not routed here. recall (past-conversation memory) is a different faculty and is never proposed by this router (owner ruling 2026-07-23).
