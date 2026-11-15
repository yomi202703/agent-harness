# Absorbed from agency-agents

Source: `msitarzewski/agency-agents`, read at `c89557f` (2026-08-01). A catalogue
of 270 role prompts plus the machinery that renders them into 16 CLI tools. The
prompts were not taken; three pieces of the surrounding machinery were. The
evaluation and what was rejected is `docs/decisions/units/d-ah-20260802-001.json`.

Read this when adding a render surface, when a roster grows large enough to cost
catalogue context, or when checking whether two skills have converged.

## 1. Surface manifest axes

The source keeps one JSON manifest per concern and lets CI fail the build when
the manifest disagrees with the code that consumes it. Two axes are worth
copying; the third line is the separation that makes them hold.

```structure
tools.json  ── one entry per render target
│
├─ format ── the renderer contract, not the tool name
│    Same `format` name guarantees byte-identical output.
│    Two tools may share a format ONLY if their rendered files are identical.
│    (`identity` covers claude-code and copilot: both take the source verbatim.)
│
├─ installKind ── the install MECHANISM, declared as upstream truth
│    per-agent   one rendered file or directory per item
│    roster      one combined file for the whole set
│    plugin      a built artifact no consumer can render as a string
│    A consumer branches on this before it branches on `format`.
│
├─ dest / scope / slugFrom ── per-target placement
│    `dest` templates carry `{slug}`; `scope` splits user from project.
│
└─ what the manifest deliberately does NOT carry
     No consumer-release state. Renderer coverage is derived from `format`
     and stays the consumer's own concern, so the shared manifest never
     encodes "this tool is ready in that app".
```

The enforcement is the other half: `scripts/check-tools.sh` fails the build when
`tools.json` disagrees with the tool list inside the installer or the converter
set inside the renderer. The same shape guards the division list. A manifest
declared as the single source of truth and never cross-checked drifts silently,
which is exactly what a copied literal does.

Why it applies here: `harnessctl` installs skills to the two targets
`registry.toml` declares (`~/.claude/skills`, `~/.agents/skills`), and
`registry.toml` carries install targets only. The `format` byte-identity
contract and the three-value `installKind` are the axes to reach for before
inventing new ones when a third target lands.

## 2. Roster-bloat routing

The problem: advertising N items in a tool's initial catalogue costs context in
every session, whether or not any of them is used. The source hit this at 270
items and answered it with `scripts/build-hermes-plugin.py`.

The shape, which is the reusable part:

- A fixed, small tool surface of four verbs: `search`, `inspect`, `load`,
  `delegate`. That surface is all the host ever sees.
- The roster lives in an on-disk JSON built ahead of time, read lazily into a
  module global on first call. Nothing is loaded until something asks.
- `search` returns summaries keyed by slug; `load`, `inspect` and `delegate`
  accept either a slug or the exact display name, so a search result chains
  straight into a load without the caller reshaping anything.
- Build-time gate: duplicate slugs abort the build rather than resolving to
  whichever entry sorted first.

The ranking inside `search` is lexical only and is NOT the part to copy: token
overlap count, plus 5.0 for a literal substring hit, plus 3.0 per query token
appearing in the name, plus 1.5 per token in the description, body truncated at
8000 characters, with a `1/sqrt(token count)` tiebreak so a focused description
beats a long body. No index and no embeddings. It is worth knowing only as
evidence that the four-verb shape does not need retrieval machinery to work at
this scale.

## 3. Near-duplicate detection

`scripts/check-agent-originality.sh` catches a new entry that is a find-replace
re-skin of an existing one. Such an entry is well formed and mergeable, so
review does not catch it.

Method:

- Strip frontmatter, lowercase, drop non-alphanumerics, split to words.
- Neutralise proper nouns FIRST (the source's regex covers country, language and
  platform names) so swapping the one distinguishing noun cannot hide the copy.
- Build k=8 word shingles, score pairs by Jaccard.
- Score each candidate against the whole existing corpus AND against the other
  candidates in the same change set. The second comparison is the one usually
  forgotten: two duplicates arriving together are invisible to a corpus-only
  check.

The thresholds do not transfer. The source uses 40 per cent to fail and 20 to
warn, justified by its own measured baseline of about 1.5 per cent worst-pair
similarity. That calibration was performed by the party holding the corpus,
which is the contaminated-measurement shape the global rule names: whoever tunes
a threshold must not hold the test set. Borrow the method, derive the threshold
on the target corpus, and have someone who did not tune it run the check.

## What was not taken, and why

- The 270 prompts. Nothing measures whether one is any good; the only content
  gate checks duplication, not fitness. Concretely, the flagship
  `engineering/engineering-frontend-developer.md` opens its Core Mission with
  "Editor Integration Engineering", specifying WebSocket/RPC bridges, editor
  protocol URIs and sub-150ms navigation latency. The identifiers `openAt` and
  `sub-150ms` appear in that one file and nowhere else in the corpus, so it is
  one project's requirements left in the most prominent entry, unnoticed.
- `scripts/install.sh`. Its core is `ln -sf` or a plain `cp`: unconditional
  overwrite, no collision detection, no transaction, no rollback. `harnessctl`
  requires a dry run, a transaction backup, and a hard failure on an unmanaged
  collision. Copying here would be a regression.
- The phase playbooks and scenario runbooks. Prose for a reader to follow, with
  no mechanism behind it.

The clone is read-only reference material and is not a harness source.
