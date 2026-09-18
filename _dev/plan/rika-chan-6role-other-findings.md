# 6役以外の探索結果

実装は 6役のみ。以下は report に残し、コードを変えない。入力は計画 Phase 5 の固定 quote 表だけ。存在しない入力は探さない。

## 入口ペア未設置

- repo: harness-architecture
- quote: AGENTS.md missing（check_entry_pair.py）

入口ペア未設置。check_entry_pair.py の対象であり、6役検知の実装対象外。この Phase では直さない。

## P3

- repo: agent-harness docs/TODO.md
- quote: P3: chatgpt-app: measure whether a second ChatGPT window

P3 優先度の TODO。6役の規則違反・陳腐化・不要ではない。実装しない。

## 他 repo の TODO

- repo: TDF 成果物/TODO.md
- quote: 変換物の色属性が失われている

所有 repo 外（TDF）の作業項目。今回の実装範囲は 6役のみ。report に残し、直さない。

## 4役未満の変なTODO

- repo: pdftomd docs/TODO.md
- quote: Push to the desktop

4役が揃っていない repo の TODO。確認対象集合外。6役検知の実装対象にしない。

## skill 空 TODO

- repo: skills/leak-check/_dev/TODO.md
- quote: ## Deferred

skill 配下の空 TODO（Deferred 見出しのみ）。6役以外として残し、この作業では触らない。
