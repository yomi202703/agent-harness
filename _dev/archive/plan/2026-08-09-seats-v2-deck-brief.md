# Brief: seats v2 — 検証可能な finding と測れるパネル

## 何を作っているか

`skills/seats` の v2 設計。seats は N 個の一発 LLM ワーカーを同じ material に対して走らせ、
各ワーカーが1つの scope と1つの `withhold`（意図的に見せない名指しの物）を持ち、互いを見ず、
メッセージを交換せず、ちょうど1回走る仕組み。dispatcher（人間）が全結果を読んでランキングする。

v1 の問題は2つあり、それが同じ穴だった:

1. finding の `evidence` が自由文字列で、下流の何も検査できない。空でない出鱈目を落とす手段がない
2. 測定が1つも無い。16席・6群という分割が価値を生んでいるかを問う手段が skill 自身に無い

finding が機械的に判定できないなら、席の質も機械的に測れない。

完全な設計は `_dev/archive/superpowers/specs/2026-08-09-seats-v2-design.md`（522行）。

## 中央の主張

> seats v2 は「席が捏造したか」を、答え合わせの鍵なしに、LLM を通さずに測れるようにする。
> それが可能になるのは、finding の事実部分を検証器が判定できる1つの命題に固定し、
> 解釈をゲートの外へ出すからである。

反証条件も設計に書いてある: 全 run・全席で `refuted_rate` が恒常的に 0 なら、この指標は情報を
運んでおらず、assertion 言語・検証器・台帳はすべて純粋な間接費であり、v2 は `decidable_rate`
だけを残して撤退する。

## settled: assertion と significance の分離

v1 の構造は「解釈 claim ＋ それを支える evidence」で、evidence が真であることと evidence が
claim を支持することは別の命題であり、後者は機械的に決定できない。ゲートは前者しか見ないのに、
昇格するのは解釈のほうだった。

v2 は事実の文だけを残す:

- `assertion` — 木についての決定可能な命題。**finding の事実部分そのもの**であって、支持材料ではない
- `significance` — なぜ効くかの散文。検証されない。常に表示する

finding ひとつに assertion はちょうど1個、または `null`。複数を許すと反証された assertion を
成立した assertion の陰に隠せてしまう。

この分離は論文に支持されていない。収集した7本のいずれもこの問題を扱っておらず、設計判断である。

## settled: assertion 言語（5型）と検証器

型は `text_at` / `symbol_present` / `symbol_absent` / `count_relation` / `command_result` の5つ。
正規表現は受け付けない。`symbol` はパーサを持たず「テキスト中の全単語一致するリテラル出現」と
操作的に定義し、コメント内・文字列内も数えることを制限として明記する。

`command_result` は `argv` 配列でシェルを通さず、allow-list は dispatcher が run 単位で持ち席は
触れない。cwd は run root 固定、env は最小固定（`PATH HOME LANG=C NO_COLOR=1`）、timeout 30 秒、
network 拒否。サンドボックスが拒否を保証できない run では全件 `unverifiable:no_sandbox` にして
**無サンドボックスで黙って実行しない**。

検証器は (assertion, run root, allow-list) → verdict の純関数で、**LLM を一切通さない**。
木を変更しない。判定時の git rev を記録して再現可能にする。

判定は5値: `held` / `refuted` / `interpretive` / `unverifiable:<理由>` / `malformed:<理由>`。
**`refuted` が唯一の kill** で、これは健全 ── 席が決定可能な事実を主張し、それが偽だった、という
機械的に決まる事実だから。`malformed`（席の落ち度）を `unverifiable`（環境の落ち度）から分ける
のが要点で、同じ袋に入れると席の品質指標が環境ノイズで薄まる。

## settled: 測定

モード選択は機械的に決まる ── **答え合わせの鍵が dispatch 前に存在すれば verifiable mode、
無ければ judgment mode。** 鍵は dispatch 時にハッシュを台帳に刻むので、結果を見た後で書き換え
られない。

軸は3つ:

- **独立性・多様性** — 席ペアの subject 集合 Jaccard。「どこを見たか」の一致であって「何を結論
  したか」の一致ではない、という限界を台帳に書く
- **パネルの精度** — verifiable mode のみ。Wilson score 区間 + CI 重なり。judgment mode では
  **報告しない。拒否することが機能**
- **席の設計の妥当性** — `refuted_rate`（捏造率、両モードで測れる）、`decidable_rate`（逃げ検出）、
  `malformed_rate`、`unique_subject_rate`（その席の限界貢献）

co-failure は「両席が `refuted` になった subject 数 ÷ 両席が共に主張した subject 数」。分母を
共有 subject 集合にするのが要点で、全 subject を分母にすると一度も重ならない2席が自動的に 0 に
なり独立に見えてしまう。**鍵を必要としないので、Condorcet が仮定する誤りの独立性が judgment
mode でも点検可能になる。**

コストは軸から降ろした（owner の決定）。ただし grok-4.7 の課金崖（prompt が 200k に達すると
そのリクエストの**全**トークンが倍額）が全席で同時に効くので、トークンを記録して台帳に出す。
ゲートではない。

ベースラインは「`withhold` 無しの1席・同じ material・1パス」。**spend の一致は行わない。**
問いは「同じ支出で勝つか」ではなく「パネルだけが出した subject があるか」。judgment mode では
**seats がベースラインに負けうるし、それを隠す指標は用意しない。**

台帳には固定形・パネル規模で伸びない1画面を付ける。`refuted` は全件出し、それ以外は計数のみ。
この画面を LLM は書かない（全項目が算術）。

## settled: 実行基盤

host は3つ。**subprocess が既定**（allow-list を強制し、席の協力なしに結果を捕まえる唯一の
経路）。herdr pane は launcher の無い残り18 kind に手を伸ばす用と、走行中を見る用。
`.claude/agents/seat-*.md` は Claude family の席用。

herdr の CLI を実測して分かったこと: `agent start` にツール allow-list オプションが無く、
`agent read` は端末出力のスナップショットにすぎない。したがって **herdr は席を「置く」だけで、
結果はファイルが運ぶ。`agent read` は payload の経路にしない。**

kind は初回使用時に `allowlist_enforced` / `hook_enforced` / `no_subagent_primitive` /
`unclassified` に分類し、**`unclassified` は席にできない**。depth 0 は慣行に落とせない。

hole は3条件（host 固有の起動成功 + 900 秒以内のファイル出現 + schema parse）。Tier 1 は
ファイル、Tier 2 は通知で、dispatcher は通知を信用せず 2 秒間隔でポーリングする。席は
`.tmp` → `rename()` で原子的に書く。これが無いとポーリングが torn JSON を読み、動いた席が
hole になる。

## settled: 撤回した主張

7本の論文を全文読む前に書いた根拠のうち7件が、5席のパネル（opus 1・grok 2・codex 2、
68 findings、hole 無し、$10.53 で 3/5 計測）で棄却された。設計文書はこの撤回表を残している ──
次の版で同じ誤読を繰り返さないため。棄却された代表:

- 「異種性はパネルの存在条件」→ 引用元の唯一の異種実験は均質に**負けて**いた
- 「集約層に LLM を入れない」→ 引用元の 22 特徴のうち 8 個が GPT-4o 呼び出しだった
- 「均質 81.5% vs 異種 27.8%」→ 合計 109.3% の重複計数だった

これを受けて異種性は**ゲートではなく記録**に格下げした。

## open — ここは決まっていない

- **このデッキが誰に向けたもので、どの決定を支えるのかが決まっていない。** 私は指定を受けて
  いないし、推測で埋めない
- **仕様書はまだ承認されていない。** 書き上げて自己レビューを通しただけで、owner のレビュー待ち。
  commit もしていない
- **「真だが些末な assertion ＋ 過大な significance」に可視化だけで足りるか。** 設計はこれを
  「消えていない、可視化されただけ」と明記して未決に残している
- **異論席の数。** 引用した実験は dissent 比率 0%→100% で一貫した最適値を示さず、
  「普遍的に有益な異論の水準は存在しない」と書いている。現行カタログは 1 または 3 に限る
- **安全弁が到達可能かどうか。** 少数意見を救出する既知手法の上位特徴は round を跨ぐ相互
  endorsement の計数だが、seats には round も席間可視性も無いので計算できない。round を足すと
  別の劣位領域に入る
- **agent host の単一 family 問題。** Claude Code の subagent は構造上すべて Claude family なので
  独立性の軸がゼロになる。パネル全体には使えない、という所までは分かっているが、その制約下で
  agent host が何に使えるのかは詰めていない
- **実装スケジュールは無い。** 実装順（トークン記録 → v2 schema と検証器と台帳 → host 追加）
  だけが決まっている
- **gossipcat との統合範囲。** Wilson score の Python 移植だけが spec の中で、それ以外は範囲外と
  書いてあるが、では何をするのかは決まっていない
