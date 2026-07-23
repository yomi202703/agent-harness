---
name: right-research
description: >-
  The owner's single front door for research, always invoked by name (/right-research). Routes any "I want to know something" want to one of the integrated information skills -- which are deliberately kept out of session context -- by proposing one route and firing only on the owner's OK. Not for maintenance, conversion, or workflow requests; not a search engine itself.
---

# right-research

A router, not a source: it decides WHERE an information want should go and asks the owner before going there. The integrated information skills (arxiv, gh-seek, gh-pulse, hn-pulse, hf) are intentionally NOT installed as runtime skills: their descriptions never load into session context, and this file is the only research entry the session sees. They live intact in the agent-harness repo and are executed by reading their SKILL.md directly (run step 6). No scripts, no state, nothing to maintain here except the single static line below. Design and owner rulings: `_dev/plan/right-research-design.md` (agent-harness repo).

## Run steps

1. Build the live inventory from the repo tree (NOT from installed skills -- the integrated ones are not installed). Resolve the repo skills root from this skill's own real path, then read every sibling's frontmatter description:

   ```bash
   ROOT=$(python3 -c "import os;print(os.path.dirname(os.path.realpath(os.path.expanduser('~/.claude/skills/right-research'))))")
   for f in "$ROOT"/*/SKILL.md; do echo "== $(basename $(dirname $f))"; sed -n '/^description:/,/^---/p' "$f" | head -20; done
   ```

   A skill whose file cannot be read simply drops out of the candidate set; append one line to the proposal noting it dropped. The router never crashes on a bad inventory.
2. Keep only information skills: a candidate qualifies when its deliverable answers "know something" -- a report, feed, digest, paper set, model list, acquisition of primary sources. Maintenance, conversion, and workflow skills (rika-chan, leak-check, xlsx-router, work-report, ...) never qualify, whatever their description matches. recall is a different faculty and is never proposed.
3. The one static route: a specific single-answer question ("what version is X at", "when did Y ship") goes to WebSearch, no skill. This line is the router's entire hand-written routing table; do not grow it.
4. Match the want against the descriptions and pick ONE route. Judgment lives in the descriptions' triggers and anti-triggers, not here; if the pick feels wrong, the permanent fix is editing that skill's description, never adding a rule to this file (a rule pile here decays into a hand-maintained routing table).
5. Present the proposal and STOP. The block the owner sees (Japanese, one block, every run):

   > 振分け案: arxiv ── 論文の網羅が本命のため。返るもの: triage 済み recs + report。所要 ~20 分。
   > これでいい? (別案: gh-seek ── 実装 repo が欲しいなら)

   The 所要 figure is your own rough estimate -- descriptions carry no time cost, so it is judged, never read from the inventory. The 別案 line appears only when genuinely torn. A combined want ("X の論文も repo も") is proposed as one ordered sequence ("arxiv → gh-seek の順で 2 本") and confirmed with a single OK. Express lane inside the router: when the owner already names the integrated skill ("arxiv で", "gh-pulse 見せて"), that naming IS the confirmation -- skip the proposal and dispatch. No match: say so honestly and offer WebSearch; never force a fit.
6. On OK (and only then) dispatch: Read the routed skill's SKILL.md at `$ROOT/<skill>/SKILL.md` -- shell state does not persist between commands, so re-derive ROOT with step 1's one-liner rather than assuming the variable survived the confirmation stop -- and follow it in place -- the Skill tool cannot load uninstalled skills, and does not need to; a skill is its instructions plus scripts, and script paths resolve relative to that skill's own directory. The WebSearch route just runs the search. An owner reply that adjusts the route ("いや repo だけでいい") is a new proposal round, not a license to fire the adjusted route unconfirmed.

## Anti-triggers

A want that is not "know something" (fix, convert, schedule, report) is not routed here. recall (past-conversation memory) is out of this router's scope entirely.
