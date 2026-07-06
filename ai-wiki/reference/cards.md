# Cards (durable memorization asset)

Cards train declarative knowledge (what / why) as an SRS asset outside chat. Read
this when the user wants to build, extend, or dump an Anki deck for a tree.

## Commands

Invoke via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH`.

| Command | Purpose |
|---|---|
| `card-draft <slug> [--model <m>]` | LLM: symbol-walk the tree → exhaustive atomic Q-A deck `cards/<slug>.tsv` (Anki-importable). Primary deck builder. |
| `card-add --slug <s> --front <q> --back <a>` | Append one extra card by hand (rare — only for synthesis the tree lacks) |
| `cards [<slug>]` | Dump deck(s) as JSON (one deck per narrative, or all) |

## How it works

`card-draft <slug>` walks the tree's bracketed symbols and turns every node into one or more atomic Q-A cards (symbol fixes the question type; uncovered nodes are reported, never dropped). Full spec lives in `scripts/prompts/card_draft.md`. Output `cards/<slug>.tsv` is Anki-importable (2-column Front/Back + `#notetype`/`#deck` headers); memory forms in the SRS, not in chat — tell the user to import and drill via spaced repetition, pacing new cards (~10–20/day), never to "study" by reading Q+A as a list (passive rereading, not retrieval). Chat-time first-learning, and the misconception cards it mints (`card-add`), both run through the discovery drill (`reference/discovery-drill.md`) — there is no separate recall drill.
