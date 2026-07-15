---
name: improver
description: >-
  Codexを意思決定役、Gemma APIを探索・列挙・要約・検証の補助役として、1プロジェクト内で次に取り組む課題をDiscoverし、人間とplanを合意してからExecute、Verify、次の課題へ進む自律改善ループ。コード、要件、設計文書を対象に、$improverまたは「次にやるべき改善を自律的に回して」で使う。具体的な単発タスク、1ファイル編集、対話的デバッグには使わない。
---

# improver

## When to invoke

- ユーザが `$improver` を指定した時
- プロジェクトの「次にやる事」を自律的に決めて改善ループを回したい時
- 単発のCodex走行では抜け漏れ・不整合・根本原因の取り逃しが起きやすいタスク群

## When NOT to invoke

- 単一ファイル / 単発の変更 — 直接 Edit すべき
- 「これを実装して」と具体タスクが既に与えられている場合 — Discover フェーズが無駄
- インタラクティブなデバッグ — このループは Plan 合意後に自律実行する設計

## Architecture

improver の責務は **2 つだけ**:

| 責務 | intent の出所 | evidence | 出力先 |
|---|---|---|---|
| **1. スコープ特定** | doc (.md / 議事録 / TODO 等) | 現コード | backlog (新規課題) |
| **2. 効果検証** | plan (実装した変更の意図) | 変更後コード / 挙動 | verdict (PROMOTE/HOLD/ROLLBACK) |

両方とも内部では同じ `check_compliance(intent, evidence)` を叩く (`improver/engine/compliance.py`)。
intent と evidence の出所が違うだけ。

その他のモジュール (gemma_subagent / gates / complete / Codex automation / bootstrap) は
この 2 つを動かすための **配管** で、improver 固有の判断はそこに無い。

### スコープ特定の内部 (Phase H, doc-first)

improver は code を読まない。**doc が source of truth、code は申告と現実の付き合わせ確認のみ**。
code を「改善視点」で読むのは gemma-worker (deadcode/inconsistency/gap/critique playbook) の役目。

```
Stage 0  doc_state.py   全 doc を gemma 並列で 1 回スキャン
                          → DocPromise [{text, declared_status, mentioned_symbols, mentioned_files}]
                          LLM calls = doc 件数

Stage 1  filter         declared_status ∈ {todo, partial, in_progress, missing, blocked, unknown}
                          + implemented 申告で mentioned_ref が消失してる drift も拾う

Stage 2  grep_verify.py 言及された symbol/file が repo に存在するか ripgrep で確認
                          → verified_present / verified_absent / contradicted / needs_attention / indeterminate
                          LLM 呼び出しゼロ

Stage 3  critic.py      全 promise を 1 prompt に投げて内部矛盾 (declared status の不一致、
                          競合する決定、依存矛盾 etc) を列挙させる
                          LLM calls = 1

Stage 4  unified_score  α·recency + (1-α)·neglect + base、critic_doubt で attenuate
                          top 5-7 件のみ Codex に提示 (Hick's law)
                          FSRS 風 next_surface_at で連続 surface 防止
```

総 LLM call:
- **小 doc のみ (各 ≤ 10KB)**: ≈ N (doc 件数) + 2 (critic 1 + focus inference 1)
- **大 doc 混在**: 10KB 超 doc は H2/H3 で chunk 分割 (default ≤ 8KB/chunk) され、各 chunk が 1 call。
  例: 18KB の STATUS.md は 3 chunk → +2 call。
- JSON parse 失敗時は 1 回 retry (max_tokens を倍に)
従来の code-first 設計 (1 promise あたり 12+ call) と比べ実測 **40-60 倍削減**。

### 全体フロー (人間ゲートは Plan 合意のみ)

```
[1] スコープ特定  improver が doc⇄code を照合 → 不整合を backlog に
       ↓
[2] Plan 対話     Codex本体の標準挙動 (人間と plan 合意)  ← improver 関与なし
       ↓
[3] Implement    Codexが実装。gemma_subagent / gates は補助  ← improver は配管のみ
       ↓
[4] 効果検証      improver が plan⇄結果 を照合 → verdict
   PROMOTE  → Codexのautomationまたはthread wakeupで `$improver --continue` を予約
   HOLD     → [3] を再試行
   ROLLBACK → [2] に戻し人間と再対話
```

### Recency signal (git diff → 現在の関心事)

Promise Tracker は git log/diff を読み、直近 N 日 (default 14) に doc が追加された行を gemma に渡して「ユーザが今やっている事 (focus)」を推論します。recently-edited な doc に紐付く promise は backlog で 1 段階 priority がブーストされます。

```
# 単体で「今何やってる?」を確認するなら
uv run --project ~/.codex/skills/improver python -m improver focus --repo PATH --days 14
```

出力: `{focuses: [{theme, evidence_files, evidence_commits, implied_next_steps, confidence}], recent_changes: [...]}`

### Discover モード切り替え

`IMPROVER_DISCOVER_MODE` (env) で制御:
- `promise+gemma` (default): Promise Tracker + gemma-worker 両方
- `promise`: Promise Tracker のみ (doc-driven 純粋形)
- `gemma`: gemma-worker playbook のみ (コード単体監査)

## Entrypoint

4 つのサブコマンド:

```
# 0) 対象プロジェクトを improver で扱えるよう初期化
#    - target/.env に WORKER_LLM_* キーを付与 (skill 側 .env からコピー/マージ)
#    - target/.gitignore に .improver/ を追記
#    - target/.improver/ ディレクトリを作成 (プロジェクト固有の state DB が置かれる)
uv run --project ~/.codex/skills/improver python -m improver bootstrap --repo PATH
```

それ以降:

```
# 1) Discover + Synthesize  (デフォルト)
uv run --project ~/.codex/skills/improver python -m improver next \
    [--continue] [--item-id N] [--rediscover] [--repo PATH]

# 2) 1 変更を verify (gemma に before/after 比較 + テスト案生成を依頼)
#    --intent は明示指定 OR --item-id で backlog から自動引出 (どちらか必須)
uv run --project ~/.codex/skills/improver python -m improver verify \
    [--intent "<plan intent>" | --item-id N] \
    --before-file BEFORE --after-file AFTER \
    [--changed-files F1 F2 ...] [--language python]

# 3) backlog item を完了マーク + (PROMOTE時) wakeup リクエストを返す
uv run --project ~/.codex/skills/improver python -m improver complete \
    --item-id N --verdict PROMOTE|HOLD|ROLLBACK

# 4) 現在の関心事を git log/diff から推論 (Recency signal 単体)
uv run --project ~/.codex/skills/improver python -m improver focus \
    --repo PATH [--days 14]

# 5) Stage 0 の doc_state 単体 (全 doc 抽出の生データを JSON dump)
uv run --project ~/.codex/skills/improver python -m improver doc-state \
    --repo PATH
```

`next` の引数:
- `--continue`: PROMOTE 後の自動継続。Discover をスキップして backlog の次へ
- `--item-id N`: 特定 backlog item を直接処理
- `--rediscover`: backlog をクリアして再 Discover

## Codex automation連携

`improver complete --verdict PROMOTE` の出力に `scheduled_wakeup_request: {delay_seconds, prompt, reason}` が含まれる場合、Codexで利用可能なautomationまたはthread wakeup機能を検索し、同じ遅延とpromptで予約する。予約機能が使えなければ、その場で安全に継続できる場合だけ `--continue` を実行し、継続にユーザー判断が要る場合は停止して確認する。skillのsubprocess自身は予約を行わない。

## gemma_subagent ラッパ (重要)

CodexがExecute中に「網羅検索 / 列挙 / 要約 / 分類」を必要とした時、
sub-agent (Explore 等) ではなく以下を優先して呼ぶ:

```python
from pathlib import Path
from improver.execute.gemma_subagent import gemma_subagent

# Pass specific files (not whole repo dirs — those become a flat ls, not searchable).
result = await gemma_subagent(
    task="Identify which of these files import module X",
    kind="search",  # search | list | summarize | classify
    inputs=[Path("src/foo.py"), Path("src/bar.py")],
)
```

注意:
- `inputs` に **ディレクトリ Path** を渡すと、その中身の `ls` 結果が prompt に入るだけで検索できません。
  ファイルパスのリストで渡すこと。
- リポジトリ全体検索が要る場合は `ripgrep` (Bash) で当たりを付けてから、hit したファイルを `inputs` に渡す。

理由: コスト最小化 + context をCodex側に温存。

## Configuration

gemma-worker と同じ環境変数を流用:
- `WORKER_LLM_BASE_URL`
- `WORKER_LLM_API_KEY`
- `WORKER_LLM_MODEL`
- `WORKER_LLM_PROVIDER`

improver 固有:
- `IMPROVER_DB_PATH` (default: `~/.codex/skills/improver/state.db`)
- `IMPROVER_MAX_BACKLOG_ITEMS` (default: 10) — Store.top_open の SQL LIMIT (≠ TOP_K)
- `IMPROVER_AUTO_CONTINUE` (default: true) — PROMOTE後にwakeup requestを返す
- `IMPROVER_TOP_K` (default: 5) — Promise TrackerがCodexに返す件数 (Hick's law)
- `IMPROVER_RECENCY_WEIGHT` (default: 0.5) — unified score の α (recency vs neglect)
- `IMPROVER_DOC_CONCURRENCY` (default: 4) — doc_state 抽出時の gemma 並列度
- `IMPROVER_DOC_CHUNK_THRESHOLD` (default: 10000) — bytes 超過で markdown を H2/H3 で chunk 分割
- `IMPROVER_DOC_CHUNK_MAX_BYTES` (default: 8000) — 1 chunk の最大サイズ
- `IMPROVER_LLM_TIMEOUT` (default: 180) — gemma 1 call の HTTP timeout 秒
- `IMPROVER_DISCOVER_MODE` (default: "promise") — promise / gemma / promise+gemma
   - default は `promise` のみ (`promise+gemma` は gemma-worker 並走で 30+ 分かかるため opt-in)
- `GEMMA_WORKER_PATH` — `promise+gemma` 時のsubprocess呼出先。未設定または実体が無い場合は既定の`promise`モードを使う。

## Output schema

```json
{
  "phase": "discover|synthesize|execute|verify|continue",
  "verdict": "PROMOTE|HOLD|ROLLBACK|null",
  "backlog_top": [ {id, source, kind, evidence, score}, ... ],
  "current_item_id": int|null,
  "metrics": { ... },
  "next_action": "human_plan|codex_execute|codex_reconsider|auto_continue|done",
  "scheduled_wakeup_request": {"delay_seconds": int, "prompt": str, "reason": str} | null
}
```

`next_action` をCodexが読んで次の挙動を決める。

## What Codex should do

- `/improver` 起動後、`next_action` を見て分岐する
- `next_action: human_plan` の時はユーザーに直接確認し、planを詰める
- Plan が固まったら Execute フェーズに入り、可能な限り gemma_subagent を使う
- Verify は skill が自動で走らせる — 結果を見て次へ

## What you should NOT do

- Discover や Verify を手動でやる (skill に任せる)
- PROMOTE後にwakeup requestを無視して重複実行する
- gemma-worker と improver の DB を混ぜる (別物)
