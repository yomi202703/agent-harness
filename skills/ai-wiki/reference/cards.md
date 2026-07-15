# Cards (discrete-fact memorization asset)

Cards are the **vocabulary / discrete-fact** layer: term↔definition, proper
noun→what/who, date→event, classification, fixed enumeration, named law/index→
statement. They train exactly what SRS is evidence-strongest at (arbitrary
discrete facts) as an asset outside chat. Read this when the user wants to build,
extend, or dump an Anki deck for a tree.

Cards do **not** carry reasoning. Causal links (why A leads to B), the logic of a
contrast, the mechanism of a pitfall, and derivations/procedures are ceded to the
discovery drill (`reference/discovery-drill.md`), which drives both causal and
procedural knowledge. Atomizing a causal chain or a derivation into single Q-A
destroys the thing being learned, so those nodes are deliberately not carded.

## Commands

Invoke via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH`.

| Command | Purpose |
|---|---|
| `card-draft <slug> [--model <m>]` | LLM: walk the tree's nodes, card the discrete-fact ones → `cards/<slug>.tsv` (Anki-importable). Reasoning nodes are routed to the drill, not carded. Primary deck builder. |
| `card-add --slug <s> --front <q> --back <a>` | Append one extra card by hand (rare: only for a discrete fact the tree lacks) |
| `cards [<slug>]` | Dump deck(s) as JSON (one deck per narrative, or all) |

## How it works

`card-draft <slug>` still surfaces every bracketed-symbol node deterministically (`extract_nodes`, so nothing is invisible), but the LLM then **classifies** each node: emit ≥1 atomic vocab card if it holds a discrete fact, or mark it `skip` with a reason if its knowledge is reasoning (→ discovery drill). Every node comes back as card or skip; a node the model neither carded nor classified is a coverage bug and is retried once. `skip` is the normal outcome for reasoning nodes — the report lists them under `nodes_routed_to_drill` so the split is transparent, and `unaccounted_nodes` flags only genuine misses. A node that names a solution and explains its mechanism yields a name-card (the name) and a skip (the why). Full spec lives in `scripts/prompts/card_draft.md`.

Output `cards/<slug>.tsv` is Anki-importable (2-column Front/Back + `#notetype`/`#deck` headers). `card-draft` is append-only, so clear the deck first when regenerating. Memory forms in the SRS, not in chat: tell the user to import and drill via spaced repetition, pacing new cards (~10–20/day), never to "study" by reading Q+A as a list (passive rereading, not retrieval). The relational/procedural layer is trained separately through the discovery drill; cards and drill divide the work by knowledge type (discrete fact vs reasoning), they do not overlap.
