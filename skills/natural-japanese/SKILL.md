---
name: natural-japanese
description: >-
  仕事の日本語文書を読みやすくわかりやすく書く・直すためのスキル。議事録（文字起こしからの議事録化を含む）、調査レポート・分析レポート、社内ガイド・マニュアル、リサーチメモ・ディスカッションペーパー・企画書・提案書・報告書・メール、スライド構成案といったビジネス文書の作成・校正、「結論から書いて」「論旨を明確に」「見出しを端的に」「専門用語をわかりやすく説明して」といった指示のいずれでも使用する。AI臭さの除去（「AIっぽい」「AI臭い」「機械翻訳っぽい」「不自然」「もっと自然な日本語に」「機械っぽい」「人間っぽくして」「単調」「〜することができる、と言えるだろう、のような言い回し」といった直接・間接・口語の指摘、AIで書いたと言われた/疑われた）、読みにくい・わかりにくい文章の改善依頼（語順がおかしい、一文が長い、何が言いたいか分からない、読点の位置がおかしい等）、note記事やブログ記事・エッセイの新規執筆（任意のテーマをゼロから書く・書き起こす依頼を含む）、既存文章のリライト・推敲、AI臭さの診断・採点（「この文章AIが書いた？」「AI臭さをスコアで出して」「どれくらいAIっぽいか判定して」という書き換えを伴わない依頼）、自分の文体を学ばせたい・プロファイル化したいという要望（過去の文章を読ませて自分らしく書いてほしいという依頼も含む）にも対応する。禁止語の除去、リズムの単調さ・段落構造の均質さ・英語統語の直訳調に加え、語順・読点・一文一義・主語述語の距離といった読みやすさの原則にも対応する。技術文書の章構成やMarkdownフォーマットの整形自体（一文一行化・引用ブロック・脚注記法など）は対象外——それは別スキルの領域であり、本スキルは文章の自然さ・読みやすさ・わかりやすさに特化する。
license: MIT
---

# natural-japanese

This package redistributes coji's `natural-japanese` unmodified. The procedure
lives in the vendored tree; this file only says where it is and what this
repository added around it. Read `NOTICE.md` before touching anything under
`vendor/`.

## Arguments

Upstream declares `argument-hint: [write|score] [quick|full|exp] [対象]` in its own
frontmatter. This repository's validator rejects that key, so the forms are
recorded here instead ── they are unchanged, and the vendored SKILL.md §「呼び出し方」
remains the definition:

- `[quick|full] <対象>` ── write or revise; the default
- `write [quick|full] <お題や素材>` ── new document from nothing
- `score [quick|full|exp] <ファイル>` ── diagnose only, never rewrite

## Where the procedure is

Read the vendored skill and follow it as written:

    vendor/natural-japanese/skills/natural-japanese/SKILL.md

Everything it names is relative to that file's own directory, so resolve its
paths from there, not from this one:

| Upstream reference | Resolves to |
| --- | --- |
| `scripts/lint.py` | `vendor/natural-japanese/skills/natural-japanese/scripts/lint.py` |
| `references/*.md` | `vendor/natural-japanese/skills/natural-japanese/references/` |
| `assets/style-profile-template.md` | `vendor/natural-japanese/skills/natural-japanese/assets/` |

The scripts carry PEP 723 dependency blocks and are meant to be run with `uv run`,
which resolves `sudachipy` and `sudachidict-core` on its own. The first run
downloads a 69 MB dictionary and takes about 40 seconds; every run after that is
around 0.1 seconds. Do not pre-install those packages into the system Python ── the
PEP 723 block is what pins them, and a system copy would shadow the pin silently.

## What this repository added

Nothing inside `vendor/`. Two things outside it:

- `harness/ai-tone/scripts/deep.py` runs the vendored `lint.py` and maps its
  findings into ai-tone's flag schema. That is the detection lane.
- `harness/ai-tone/scripts/rules.py` carries 55 lexical rules ported from the
  vendored `FORBIDDEN_PHRASES` and `TRANSLATIONESE_PATTERNS`, so the always-on
  hook can see them without paying for a morphological analyzer.

## The line against ai-tone

This skill writes and rewrites. ai-tone does not ── it flags and collects the
owner's fix/leave verdicts, and rewriting on the owner's behalf destroys the
data it exists to gather. Do not let this skill's revision loop run against a
document ai-tone is collecting verdicts on in the same session. If both apply,
the owner decides which lane the document is in, and it stays in that one.

Scoring (`score`) is the overlap: it diagnoses without rewriting, and it is safe
to run alongside ai-tone. Rewriting is not.
