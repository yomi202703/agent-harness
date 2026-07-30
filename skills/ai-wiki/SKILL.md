---
name: ai-wiki
description: >-
  Personal study vault (`~/ai-wiki/`) for learning from educational sources via problem-driven narrative trees. Use for drafting and studying trees, cards, derivation spines, subject DAGs, and generating or minimally revising source-grounded problem sets in the foundation, application, or mixed profile. Not for answering a one-off question about a topic, and not for spaced repetition or learner-state tracking.
---

# ai-wiki

## Hard rules

1. narrative trees are the primary content unit, and the user's read surface is the tree rendered through chat. Do not file-ize concept definitions.
2. Source is the single source of truth. `sources/` pages are never overwritten. 
3. Wikilinks are the primary currency. Unresolved `[[slug]]` renders as Obsidian "unresolved" - acceptable and normal.
4. narrative tree = working hypothesis. No citations / confidence tags in tree bodies. Verification is the machine's job. 

## Vault layout

```
~/ai-wiki/
├── narratives/<slug>.md      # primary content (declarative: what / why)
├── narratives/_index.md      # auto-generated forest index
├── sources/<src>.md          # immutable originals (arxiv or user md)
├── derivations/<slug>.md     # procedural: subgoal-labeled derivation spines (lazy)
├── derivations/_index.md     # auto-generated, grouped by anchor narrative
├── derivations/_targets/<src>.md  # derivation-scan manifests (台帳)
├── notes/<slug>.md           # friction-driven, user-curated (lazy-created)
├── maps/<subject>-dag.json   # 教科 DAG (俯瞰地図) の真実源 - 手書き (LLM authoring)
├── maps/<subject>-dag.html   # 上記から subject-dag-render が生成する静的 SVG ビュー (file:// 可)
├── maps/_index.md            # auto-generated 全マップ一覧表 (file:// リンク, 外部ブラウザで開く)
├── structures/<subject>-統合一枚.md  # 科目全体を1枚に畳んだ 2D 統合ビュー (理解用 ref・手作り)
├── structures/README.md      # 統合一枚の形式仕様・横展開の雛形
├── index.md                  # auto-generated stats + dead links
├── log.md                    # append-only operation history
└── manifest.json             # source delta tracking
```

## Dispatcher + feature routing

All commands run via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH` (default `$AI_WIKI_ROOT` or `~/ai-wiki`).

Load the relevant reference file before working in a layer.

| When the user wants to… | Read | Commands |
|---|---|---|
| draft a tree from a source / re-measure coverage / lint the vault | `reference/narrative.md` | `narrative-draft`, `coverage-recheck`, `narratives`, `lint` |
| build/extend/dump an Anki deck | `reference/cards.md` | `card-draft`, `card-add`, `cards` |
| *learn* / study / 勉強する a tree or DAG | `reference/discovery-drill.md` | (chat behavior, no command) |
| scan/draft a derivation spine (problem-generation input) | `reference/derivation.md` | `derivation-scan`, `derivation-draft`, `derivations` |
| generate/revise foundation or application problem sets | `reference/problem-set.md` | `problem-set-validate`, `problem-set-diff` |
| author/validate/render a 教科 DAG (俯瞰地図) | `reference/subject-dag.md` | `subject-dag-render`, `subject-dag-validate`, `subject-dags` |
| build/maintain a 統合一枚 (whole-subject 2D dedup understanding view) | `reference/統合一枚.md` | (hand-built, no command) |
