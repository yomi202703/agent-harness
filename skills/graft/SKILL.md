---
name: graft
description: >-
  AI 開発ツール/agent 設計の領域で、設計として重要な物を「人気になる前に」拾う早期警戒レーダー。既存のレジストリ・トレンドは人気順=構造的に遅い(人気になった頃=薦められる頃に出る)ので使わない。低遅延の源(新着 arxiv・作成の新しい GitHub repo・release note)から新着順に広く集め、複数 agent が「人気でなく設計の中身」で重要度を判定し、日付つきの radar ログに貯める。他人が後から薦めてきた時に既にログ済み(被薦テスト)なら遅れていない。値する hit だけ深く理解し、採用できる設計パターンを抽出して自分の設計への反映を提案する(提案止まり・自動編集しない)。トリガー: 「graft」「レーダー回して」「最近の設計、遅れてない?」「これ取り込める?」。特定の問いに答える検索ではない。
---

# graft

痛みは「気づくのが遅い」こと ── 優れた設計思想を、他人に薦められて初めて知る。AI 時代に遅れることは禁忌。graft はその遅れを潰す早期警戒レーダー。

芯: 人気順を使わない。既存のレジストリ・トレンド・star 順は全て人気順で、人気になった頃に出る = 薦められる頃に出る = 構造的に遅い。graft は recency(新着)で広く集め、良さ(設計的重要性)は人気でなく中身で判定する。

## 分業(zeitgeist と同型・向きが逆)
- 網羅は script。fetch.py が低遅延の源を新着順に集め candidates.json に書く。人気順の並べ替えはしない。
- 判定は LLM(複数 agent)。候補を読んで「設計として重要か」を中身で判定し、radar ログへ。ここが唯一の難所で唯一の差別化。
- 反 SNS 線(zeitgeist 継承): 既読/クリック/pick の挙動 state は持たない。持つのは radar ログ(何をいつ拾ったか)だけ。

## radar を回す(Phase 1-3・最小形)

1. 網羅 fetch:
   `python3 ~/.claude/skills/graft/fetch.py`
   低遅延の源(新着 arxiv〔cs.AI/SE/CL/MA/HC〕・作成が新しい GitHub repo・watchlist の release)を新着順に集め candidates.json を上書き、digest を stdout に出す。

2. 良さ判定(複数 agent・難所)── 2段。star 数やトレンドを根拠にしない。
   - 段2a 短リスト化(安い・要旨で): candidates.json を agent に読ませ、excerpt/abstract/changelog の中身だけで「設計として見込みあり」を 15-20 件に絞る。ここは要旨判断でよい(まだ確定でない)。この段は sonnet でよい。
   - 段2b 一次資料で確定(質の芯・deep-strict): 短リストの各件を、実物の全文を読んで確定判定を下す。要旨だけで結論しない ── 全文でしか読めない核(論文の ablation 等)が要旨判定を覆すことがある。
     - 全文の取り方: `python3 ~/.claude/skills/graft/fulltext.py <url> <outfile>` で本体を落とす(arxiv は全文 HTML、その他 PDF は pdftotext)。WebFetch の 10MB 上限はツール制限で本体でない ── 論文 PDF は数百KB、自分で取れる。取った全文を agent に読ませて判定する。
     - 独立性を効かせる: 同じ判定を複製しない。レンズを散らす ── (i)転用性〔自分の skill/harness/CLAUDE.md/ivy、および design/UI 制作(生成 UI・Figma MCP・design hermes 等)に具体的に効くか〕(ii)新規性〔本当に新しい機構か・既知の言い換えでないか、反証寄りに読む〕(iii)射程〔その1件に閉じず設計原則として一般化するか〕。件ごとにレンズを回すか、重要候補は2レンズに当てて一致を取る。agent 設計と design/UI は別領域 ── 候補の領域に合うレンズを当てる。
     - taste rubric: `~/.claude/DESIGN-OPINIONS.md` があれば読み、転用性レンズの基準に owner の明示した設計信条を使う(判定の暗黙 prior 依存を接地する)。無ければこの一手は飛ばす。
     - 判定 agent はモデル明示(段2b の確定=opus / 段2a の短リスト=sonnet)。session 継承・Fable は使わない。
   - 収束で merit を決める: 独立に複数が高評価へ収束=high、割れる=mid、片方だけ/信号薄=hold。hold は捨てず低確度で残す(後で人気が来た時に被薦テストで拾い直せる)。
   - LLM-as-judge は表現レベルの bias を持つ(radar ログ 2607.11871)。だから単一判定に依らず、独立レンズの収束を取る ── この skill 自身の判定設計への戒め。

3. radar ログ化: 判定を notes.json(下記の形)に書き、
   `python3 ~/.claude/skills/graft/log.py add <notes.json>`
   で radar ログ(~/.claude/graft-lib/radar/log.jsonl)へ合流する。url で dedup、既出は初出日付を保持して再観測を追記。

notes.json の形:
```json
{"entries": [
  {"url": "...", "title": "...", "source": "arxiv:cs.AI",
   "why": "なぜ設計的に重要か 1-2行(中身)", "merit": "high"}
]}
```

## 被薦テスト(遅れていないかの確かめ)
`python3 ~/.claude/skills/graft/log.py recall <語>`
他人に薦められた物の名/URL/語で radar ログを引く。既にログ済み(薦められた日付より前)なら遅れていない。無ければ源の穴 ── その分野の源を足す(fetch.py の GH_QUERIES / ARXIV_CATS / watchlist)。
`python3 ~/.claude/skills/graft/log.py digest` で直近のログを見る。

## ワークショップ(Phase 4・値する hit だけ・提案止まり)
radar の上位で「深く取り込む価値あり」と判断した hit だけ、複数 agent で深く解析(一次資料)→ 採用できる設計パターンを検証つきで抽出 → `~/.claude/graft-lib/patterns/` へ entry 化 → 自分の env(既存 skill 群/CLAUDE.md)への採用ブリーフ+具体編集案。編集はしない ── 実換は人が別途承認する。

動画 hit(YouTube レーン・IndyDevDan 等)は Phase 4 の入力を動画にしただけ ── 見る手間を消す:
- `python3 ~/.claude/skills/graft/video.py <youtube-url> <outfile>` で transcript を落とす(yt-dlp 経由・手動字幕優先/無ければ自動字幕・`--lang en,ja`)。yt-dlp が無ければ導入を促して止まる。
- transcript を一次資料に、上のワークショップを回す(DESIGN-OPINIONS.md を taste rubric に読み、ivy/env への適用ブリーフ)。浅い/宣伝的な動画は「採用なし+一言」で畳む ── 見ないで済ませるのが値。

## 定期化(Phase 5・忘れて遅れないため)
「遅れない」は継続前提。気が向いた時だけ回すと忘れる。radar を定期実行に載せる(/loop か cron・既定案 週次)。前回からの新着だけ見たい時は candidates.json の generated_at 以降で絞る。

## 触ってはいけない線
- 人気順の源を主軸にしない(それが遅さの原因)。star/トレンド順で並べ替えない。
- 挙動 state を持たない(radar ログ以外)。personalization は入れない。
- 出口は提案まで。自分の skill/CLAUDE.md/設定を勝手に書き換えない。
- 散らす agent はモデル明示(判断=opus / 機械=sonnet)。session 継承・Fable は禁止。
- 良さ判定・パターン抽出は一次資料(実物)を読んで下す。要約だけで結論しない。

## ファイル
- fetch.py: 低遅延 fetcher(新着軸・stdlib)。源の追加は fetcher 関数を1つ足す(条件=per-item timestamp が無認証の公開口で取れること)。watchlist.json = release を追う repo 台帳。
- log.py: radar ログ管理(add / recall〔被薦テスト〕/ digest)。
- 生成物(candidates.json)と ~/.claude/graft-lib/ は commit しない。
