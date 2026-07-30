# design: session-cut(継続性の層。コストの層は環境変数に置き換えて破棄)

brainstorming 2026-07-30、superpowers:brainstorming 経由。調査は gh-seek vault `~/research/gh/token-thrift/`、実測は `~/research/token-audit/`(スクリプト10本 + results.md + baseline-threshold.txt)。参照元 alekspetrov/navigator @ a0fb0e3 はコードを取らず形式と実測事実のみ。設計は grok 3体(反証 / 裏付け / 検証、grok-4.5 effort=high)の査読を経て、初稿から主張の半分を破棄した ── 破棄の経緯は「初稿から何が変わったか」節。

## 目的(生まれる変化)

セッションを切っても失わない状態にする。コストを下げる目的はこの文書から外した(下記のとおり環境変数1本が機械的に代替したため)。

## 根拠(実測。数え方の限界も併記)

一次情報は `~/.claude/projects/**/*.jsonl` の `message.usage` カウンタ。

数え方の限界を先に書く。1回の API 応答に対して同じ usage を持つログ行が2-3行出るため、行を数えた絶対値は約2倍に膨らむ。`message.id` で重複排除すると main の実応答は約63,000で、行数の132,285ではない。比率と分位点は重複が同じ usage を共有するので影響を受けない。以下、絶対値は行計数のもの、比率は両方の数え方で保つ。

- 入力側コストの内訳はメインループが支配的。重み 1/1.25/0.1 で 74.4%、TTL を考慮した 1/1.65/0.1 で 76.7%、重みなしの生トークン量で 82.5%。どの取り方でも main が主。
- メインの ctx/ターンは中央値 178,433、p75 314,630、p90 443,043、最大 782,448。200K を超えるターンは 46.2%(2026-07-30 凍結値、`baseline-threshold.txt`)。
- 200K 超過分は 9,107,411,984 トークン = メイン入力の 32.2%。これは gross の上限値であって節約額ではない ── 切った先で読み直す分を引いていない。請求重みで見ると約1.17B、全入力側の約22%。
- compact は 67 回のうち 66 回が手動、自動は1回。手動の preTokens は p10 359,988 / p50 536,172 / p90 660,444。既定の自動閾値が窓 − 13,000(`opus[1m]` で約987K)なので、自動はほぼ到達していなかった。
- compact は作業の区切りではない。境界の 91% で、その後 50ターン以上の作業が続いた(後続ターン中央値 448、後続の人間発話中央値 39回)。5ターン以下で終わったのは 4%。
- context の成長は1ターンあたり中央値 1,219 トークン(n=59,998)。compact 直後は 61,388 まで落ち、直後の cache_create は 38,002。
- コストはセッションに集中する。上位10%のセッションが超過(請求重み)の 87.9% を持つ。

推定であって実測でない数字は2件。`~/.claude/CLAUDE.md` の 2,706 トークンと skill 26本の 2,662 トークンは、いずれもファイルサイズ ÷ 4 の見積りで、usage カウンタからは出せない。

## 初稿から何が変わったか(grok 3体の査読結果)

破棄した主張。

- 「2段閾値でコストを下げる」。超過分の 80.6% は 200-400K の帯にあり、そこは初稿ではオーナーに知らせるだけの帯だった。モデルに1行入る 400K 超は超過の 19.4% しかない。完全に遵守されても全入力コストの約4%にしか届かず、残りは人の注意力に依存する。看板が実体を上回っていた。
- 「32% を節約する」。gross の上限値を節約額として書いていた。スクリプトは "upper bound" と出力しており、文書がその語を落としていた。
- 「Stop の additionalContext は未確定」。公式ドキュメントに記載があり、経路は存在した。手元の観測が空だったのは既存フックが何も出していないためで、経路の不在の証明ではなかった。ただし意味が違い、次ターン冒頭ではなくその場でモデルを再起動させる(連続8回上限)。
- 「navigator はトークン使用量を一切読まない」。`scripts/session-stats.sh` と `skills/nav-start/scripts/otel_session_stats.py` が読む。正しくは「フック経路に context 閾値が無い」。
- navigator の規模を「524ファイル / 32,692行」と書いていた。32,692 は Python のみで、tree 全体は 131,746 行。範囲の違う数を並べていた。
- 「tabby-claude-status の登録に触らない」。その登録はこの設計を書いている最中に別セッションの `8336e2f` で hooks.toml から外れていた。

コストの層の代替として採ったもの。

`CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` をバイナリから発見した。閾値は `threshold = window - 13000`、この変数が 0<pct<=100 なら `min(floor(window * pct/100), window - 13000)`。`~/.claude/settings.json` の env に 30 を置いた(1M 窓で約300K)。モデルの遵守もオーナーの注意も要らない機械的な統治で、帯に関係なく効く。決定と根拠は `docs/decisions/units/d-ah-20260730-021.md`。

変数名が `PCT_OVERRIDE`、コード上は `testPctOverride` として読まれる内部ノブで、ドキュメント化された設定ではない。将来消える可能性がある。消えれば compact が走らなくなるので気づけないわけではないが、支えている前提としては弱い。

## 残る設計(継続性の層)

```structure
┌ セッション走行中
│
├─ Stop hook  harness/hooks/cut_watch.py   (1ターン1回、モデルを介さない)
│   │
│   ├─ transcript を前回 offset から末尾まで1回読む
│   │   ├→ offset を失った   → 全走査を避けて末尾 N MB だけ読む(最大 transcript は 93.4MB)
│   │   └→ 読めない / torn   → marker を作り直し systemMessage に1行(decay)
│   │
│   ├─ 抽出  cwd / git branch / 触ったファイル / 実行コマンド
│   │
│   └─ deposit  ~/.local/state/agent-harness/session-cut/<slug>/<sessionId>.md
│                tmp へ書いて rename。writer / date / ttl / consumer / schema / fold rule を持つ
│                fold rule = 次の Stop が同じ sessionId のファイルを上書き、ttl 切れで失効
│
├─ 分岐点  モデルが why を1-3行だけ marker に追記(規約であって機構ではない。強制しない)
│
▼
セッション終了 / オーナーが切る / compact が走る
│
└─ 次セッション
    └─ SessionStart hook  harness/hooks/cut_sense.py
        ├─ <slug>/ の marker を全部読み、date の新しい順に並べる
        │   ├→ 自分と同じ cwd の生存 marker → 先頭に出す(6,000 バイト上限)
        │   ├→ 他セッションの生存 marker    → 「他に走行中/直近の作業がある」と1行だけ出す
        │   ├→ ttl 切れ                    → 無視して破棄、cold start
        │   └→ schema 不明                 → 黙って捨てず systemMessage で表面化
```

## 決定事項

- marker はセッション単位のファイル、索引は repo slug のディレクトリ。初稿の `.active` 単一ポインタは破棄する。同一 repo で1分以上重なる同時セッションが agent-harness の tree だけで37組あり、最後に書いた方が勝つ設計は継続性の層をコストと無関係に壊す。
- slug は git toplevel から作る。worktree は toplevel が worktree 側を返すので marker が分かれる。これは意図した挙動として記録する ── worktree は独立した作業単位であり、跨いで文脈を引き継ぐ方が事故になる。
- 逐次で積む。閾値で一回書く形は採らない(全文脈を読む要約パスは compact と同じもの)。
- 機械的事実は hook、なぜはモデルが分岐点だけ。モデルに定期更新させる形は採らない。
- 書き手は Stop hook 1枚。ツール単位ではなくターン単位。
- 利用者向けの出力は JSON の `systemMessage` を使う。stderr は使わない ── フックに制御端末は無く、stderr は利用者に見える経路として文書化されていない。
- Stop hook の timeout は既定の 5 秒では足りない。最大 transcript が 93.4MB あるため、offset 前提でも初回は長い。20 秒を置く。
- ttl は 72 時間。根拠は弱く暫定。
- compact は殺さない。

## 触ってはいけない線

- グローバル CLAUDE.md への追記は1行のポインタまで。
- skill を新設しない(description が全セッションに常時ロードされる)。
- 既存の handoff 規約と四役 doc の役割定義を変えない。
- decisions 台帳は減衰対象外。marker の ttl はこれに及ばない。
- exec-guard の登録に触らない。

## 参照元から取らなかったもの

- `nav_pre_compact.py`(330行): 逐次で積む設計では仕事が重複する。compact の瞬間に marker は既に最新。
- `nav_session_start.py`(428行): 必要なのは `.active` を読んで marker を出す部分だけで、残りは navigator 固有の節。加えて `.active` 方式そのものを破棄した。
- `nav_read_guard.py`(290行): `.agent/` 配下の読みを数えるが、ここに `.agent/` は無い。Read は1回 9-17KB でこの hook が防ぐ病状が出ていない。
- 非 atomic な marker 書き込み(`nav_pre_compact.py:316` の `write_text`): 持ち込まず tmp + rename にする。

取ったもの: marker を markdown 本体として持つ形式、resume 時に先頭へ hoist する挙動、6,000 バイト上限、そして「PreCompact は必ず exit 0(自動 compact で exit 2 を返すと要求が失敗する)」。

## 受け入れ基準

1. `cut_watch.py` と `cut_sense.py` が `harness/config/hooks.toml` に登録され、`harnessctl --machine mac-main install` の後 `audit` が全 target `ok-link` を返す。
2. marker が `<slug>/<sessionId>.md` に atomic に置かれ、writer / date / ttl / consumer / schema / fold rule を持つ。ttl 切れは無視され、schema 不明は `systemMessage` に出る。
3. 同一 repo で2セッションを同時に走らせても、互いの marker を上書きしない。新セッションは自分の cwd の marker を先頭に出し、他セッションのものは1行の存在通知に留める。
4. worktree と本体で slug が分かれ、marker が混ざらない。
5. Stop hook が deposit を止めた場合、marker の date が更新されなくなり、ttl 到達で cold start に落ちる(初稿の基準5は反証不能だったため差し替えた ── deposit が無ければ marker も日付も無く、避けたい沈黙のまま合格していた)。この遷移は `systemMessage` に出さない: 期限切れは `docs/traces.md` が「無視してよい」と定めた正常な減衰であり、正常な減衰を毎回報告すると報告が意味を失う。異常(schema 不明)だけを報告する。実装時に狭めた(`_dev/plan/session-cut-impl.md` の対応表)。

## 検証

継続性の層はコスト指標では測れない。測るのは、新セッションが前の作業を正しく先頭に持っているか、同時セッションで混ざらないか、の2点のみ。

コスト側の検証は環境変数の担当に移った。導入日以降のセッションだけで `cut_threshold.py` を回し、200K 超のターン比率が凍結値 46.2% から下がるかを見る(`baseline-threshold.txt`)。閾値を触った側が判定用データを後から作れないよう、基準は導入前に凍結済み。

削減率だけを測って良しとしない。gh-seek で読んだ governor のベンチが、caveman 方式は 69.2% 削減で平均 0.6 項目を落とし、選択的な方式は 45.9% 削減で欠落ゼロだったことを示している。compact 閾値を下げれば要約回数が増え、落とす回数も増える。失う側は数字にならないので、オーナーの体感が唯一の計器になる。体感が悪化したら、数字が良くても閾値を戻す。

## 進め方

環境変数の結果が出るまで、この継続性の層は着手しない。compact の頻度が変われば marker に必要な内容も変わるため。1週間後に `cut_threshold.py` を回し、体感と併せて判断する。
