# tabby-integration task ledger

plan: `_dev/plan/tabby-integration.md`。orchestrate 実行の task 状態。

## Phase 0 決定(main, 2026-07-17)
- tabby repo WIP = dispatch ボタン撤去(完了・documented・webpack 通過)。元 repo で commit して凍結してから import。
- Phase 3 = (a)。harnessctl に `SurfaceEntry` + `os.symlink` の transactional 機構あり(scripts/harnessctl.py L204 entries(), L378 os.symlink)。新 entry で hook を `$HOME/.local/bin/tabby-claude-hook` へ配置。hooks.toml の external_script 登録は不変(settings.json パス不変 = live グロー維持)。
- 配置先 = `packages/tabby-claude-status/`。hook ソース = `packages/tabby-claude-status/hooks/tabby-claude-hook`(プラグインと STATE_DIR リテラル二重定義の密結合ゆえ共置)。node_modules/dist は agent-harness .gitignore で除外。

## スコープ確定(実行中に判明・main+owner 2026-07-17)
- tabby monorepo の5プラグインのうち ai-assistant / scroll-fix / ssh-button-bar は他人 upstream の clone(独自 remote 付・元 repo .gitignore で意図的に非 vendoring・symlink 稼働)。owner 自作は src(グロー本体 tabby-ivymee-claude-status)と tabby-ime-fix のみ。
- owner 判断 = 自作2つだけ取り込む。他人3クローンは非 vendoring のまま(public 化時の foreign remote/ライセンス回避)。T1 の現状が正にこれ。
- root package.json は entry `./src/index.ts` の自己完結・除外3プラグインへの参照ゼロ → ビルドは glow 本体 + tabby-ime-fix の独立2本。

## Tasks
| id | owner | status | goal | dep |
|----|-------|--------|------|-----|
| T1 | implementer(sonnet) | done | tabby WIP commit(ee52d26)→ 追跡41本 + hook を packages/tabby-claude-status/ へ import(364K, node_modules無)。R1=main検算OK | - |
| T2 | implementer(sonnet) | done | 両プラグイン dist 生成OK。root クリーン。ime-fix は upstream peer 衝突で --legacy-peer-deps 要(→T5 で .npmrc+docs) | T1 |
| T3 | implementer(opus) | done | harnessctl に SurfaceEntry("tabby/claude-hook") 追加、hooks.toml 不変、28 tests pass。R3=main検算+独立レビュー、diff 作り直し不要 | T1 |
| T6 | implementer(opus) | done | transplant を「source は agent-harness 同梱」モデルへ更新(capture/restore/SKILL/CLAUDE/scope/decisions)。旧パス残存4件は履歴凍結の言及のみ。R6=main検読OK | T1 |
| T4 | implementer(opus) | done | secret 走査 clean(42ファイル、本物 0、変更なし)。T4 自体が検証 | T1 |
| T5 | implementer(opus) | done | .npmrc + README「Tabby plugins」節 + WINDOWS + ADR + STATUS/TODO 更新。R5=main検読OK(house style 準拠) | T1,T3 |

## 並行セッション・ハザード(最終 commit で厳守)
- 別セッションが `skills/ivy/` を大量 staged 削除 + SKILL.md 変更 + untracked 化で再編中(ivy 退役 2026-07-17)。私の tabby 作業と無関係。
- 最終 commit は tabby 統合ファイルだけを明示パス指定で: `packages/tabby-claude-status/ scripts/harnessctl.py tests/test_harnessctl.py .gitignore README.md WINDOWS.md docs/STATUS.md docs/TODO.md _dev/archive/decisions/2026-07-17-tabby-integration.md skills/transplant/`。
- 巻き込み禁止: `skills/ivy/`(他セッション staged)、`packages/personal-ops-skill/.../self_model_automation.py`、`skills/pdf-to-md/MEMORY.md`(既存 dirty)。パス指定なし commit は絶対にしない。

## 統合不変条件(main が最終 commit で保証)
- R3 指摘: SurfaceEntry("tabby/claude-hook") の source は今 git 未追跡。最終 commit に `packages/tabby-claude-status/`(hooks/tabby-claude-hook 含む・node_modules/dist は .gitignore 除外)を必ず含める。含めないと fresh clone で dangling symlink → probe broken + フック実行エラー。
- 無条件 entry のため、将来 Tabby マシンへ scope するなら entries() と hooks.toml の2箇所を戻す(現時点は新害なし・TODO へ留意記載)。

## Reviews
- R1(T1)=main検算, R3(T3)=独立レビュー(NEEDS_DECISION→統合不変条件で解決), T4=検証task自体, R5(T5)/R6(T6)=fresh reviewer(opus)。
- 最終: branch 全体の独立 review(opus)= APPROVED。三点測量(README/transplant/ADR 同一モデル)・commit 完全性・スコープ・secret・house style・巻き込み無し を確認。
- レビュー指摘 minor: transplant/reference/windows.md(L3/L56)が file: dep 書き換えを restore_win.ps1 が自動でやる旧枠組みのまま。→ T6 に1行追補を戻す(進行中)。WINDOWS.md 既存行の em-dash は pre-existing(統合の diff 外・対象外)。

## 完了(main, 2026-07-17)
- commit `6c02b46`「Integrate the owner's Tabby plugins and attention hook into agent-harness」(59 files)。明示パス指定で tabby 統合のみ。ivy 並行作業・既存 dirty2件は温存(post-commit で取りこぼしゼロ確認)。
- push は未実施(owner の指示待ち)。repo は public 化に耐える状態になったが、可視性の変更は owner のトリガー。

## 統合 validation(main, 2026-07-17)
- `python3 -m pytest tests -q` → 37 passed。
- ime-fix: node_modules 削除後の素の `npm install` → exit 0・0 vuln(.npmrc が peer 解消、T2 懸念クローズ)。
- `harnessctl install --replace --dry-run` → `LINK tabby/claude-hook -> packages/tabby-claude-status/hooks/tabby-claude-hook`。
