# 教科 DAG layer (俯瞰地図)

教科 DAG は上位層:1 教科の全 tree を、章順でなく問題構造で疎な有向非巡回グラフに再切断した俯瞰地図。read this when the user wants to author, validate, or render a subject-wide map.

## Commands

Invoke via `python3 ~/.claude/skills/ai-wiki/scripts/dispatcher.py <cmd> [args]`. JSON to stdout. All accept `--vault PATH`.

| Command | Purpose |
|---|---|
| `subject-dag-render <slug>` | 機械: `maps/<slug>.json` (真実源) を検証 → 自己完結 HTML `maps/<slug>.html` を生成 (JS 不要の静的 SVG。`file://` で開け、Obsidian の HTML viewer でも `<script>` に依存せず描画される)。ホバーで要約 (SVG `<title>`)、クリックで右パネル詳細 (CSS `:target`)、`obsidian://` で出所 tree へ。配色は region 宣言順に自動付与。HTML は生成物、手で触らない。レンダー時に `maps/_index.md` (一覧表) も全 json から再生成する。 |
| `subject-dag-validate <slug>` | 機械: `maps/<slug>.json` を検証 (id 重複・dangling edge・未知 kind・region 不整合 → error / tree 不在・未配線 tree → warning)。 |
| `subject-dags` | 機械: 全マップを validate し `maps/_index.md` を再生成 (`narratives` / `derivations` と対)。新マップ追加後やまとめ点検に。 |

## 二層で運用する

- 上層 = 教科 DAG (`maps/<subject>-dag.{json,html}`): 非線形・合流ありの全体像。一見性 (gestalt) 担当。疎 (骨格ノード ~12-18 個)。役割は二つに分かれる: `json` は AI 用、`html`/SVG は人間用の視覚 gestalt。
- 下層 = 既存の章/講 tree (`narratives/`、無改変): 一塊の詳細な流れ。学習担当。各 DAG ノードの `trees` が出所 tree へ降りる配線。

機械と判断の分離 (スキルの哲学通り):
- 判断 = LLM が `maps/<slug>.json` を手で書く (slug は `<subject>-dag`。下記手順)。トポロジー発見・再切断・配置は判断であり、決定論化しない。
- 機械 = `subject-dag-render` / `subject-dag-validate` (`scripts/subject_dag.py`)。JSON を真実源に検証・描画。HTML は生成物 (手で触らない)。schema は `subject_dag.py` の docstring。

## authoring 手順 (LLM)

1. 全 tree を自分で読む。見出し + ROOT + 各節の「だから次の問題」+ 本文。出所を grep で済ませない。
2. トポロジーを発見する (押し付けない)。形はフィールドが決める。実例: 計量経済学=収斂 (多数の問題→1 標準)、産業関係論=拡散 (1 核→5 領域、再収斂せず)、産業組織論=基準+逸脱 (需給を合流させ基準→逸脱を枝で)。同じ表現が分野ごとに逆の地形を映すのが価値。一本道に潰さない。
3. 疎な骨格ノードへ再切断。章と 1 対 1 にしない: 散った一問題を merge、一章の別問題を split。各ノード `desc` は参照ゼロの数行、`trees` に出所 tree (複数可) を配線。
4. エッジを問題構造で張る。`kind`: `flow` (論理の本筋) / `join` (合流=複数親、木で描けない核) / `fan` (分岐・拡散) / `cross` (枝間に残る細い共有の糸) / `dissolve` (消滅)。`label` 任意。
5. 決定論的レイアウト。`layer` (縦=論理段) と `col` (横) を手で置く。背骨 + 分岐/合流で、force 配置の毛玉を避ける。同層の水平エッジは避ける。
6. `maps/<slug>.json` を書く → `subject-dag-validate <slug>` で検査 → `subject-dag-render <slug>` で HTML 生成 (`maps/_index.md` も自動更新)。一覧 `maps/_index.md` のリンクから外部ブラウザで開く。
