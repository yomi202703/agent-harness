# anywhere-agents から何を取り込むか

## 目に見える変化

台帳が出自について嘘をつかなくなり、`~/.claude` に他人の設定が黙って着地しても気づける状態になる。取り込みそのものは、当初想定より遥かに小さい。

## 決まったこと

### 取り込み候補の大半は、現物に当てたら不要だった

探索直後の見立てでは「書き込み前の drift ゲート」が最上位の steal だった。agent-harness の実装を読んで撤回する。

- agent-harness は surface を symlink で配る(`~/.claude/skills/ivy -> Projects/agent-harness/skills/ivy` を実物で確認)。手編集は repo 側のファイルに着地するので、git がそのまま検出器になる。anywhere-agents がコピーで配るからハッシュ照合を必要としているだけで、前提が違う。
- 可変なマージ対象(settings.json / state.json / codex config.toml)は、既存を退避してから書き、manifest に記録し、失敗時は `_restore` で戻す(harnessctl.py:248-267, 330-376)。上書きは復元可能。
- `_surface_status` は「symlink かつ同内容」以外を drift と判定済み(harnessctl.py:238-245)。
- merkle ハッシュは既にある(skillctl.py:53 `tree_hash`)。
- 生成物マーカーも既にある(`harness/generated/AGENTS.md` 1行目)。
- owners refcount(誰がこの内容に依存しているかを数える仕組み)は不要。source repo が1つなので答えが1つしかない。
- `check-parity.sh` も不要。あちらは「2つの repo の差分を事後に比較する」方式で、こちらは「1ソースから symlink で構築する」方式。戦略が逆で、こちらの方が強い。
- noise-budget gate は他人の hook を統治する仕組み(first-party は明示的にスキップされる)。原則「すべての拒否は治し方を同梱する」だけ取ればよく、それは global CLAUDE.md の規則4 に既にある。

### 残る候補は2つだけ

- context 肥大のバイト上限テスト。生成される全 agent 向けファイルのサイズを測り、上限超過で落とす。理由は「AGENTS.md の1バイトは全セッションの context に永久に課税される」。現状 11.9KB(upstream は 43.9KB)。**これは私の見立てだが**、上限は 16KB あたりが妥当。価値は今の数字ではなく「静かに太るのを止める」ことにある。
- per-user ロック。harnessctl にロックが無い(grep で確認)。同時に install が走ると `~/.claude/settings.json` を両方が書く。ただし発生頻度は低く、優先度は上のテストより下。

### statusline.py と agent-quota.py は anywhere-agents 由来

逐語一致で確認済み(docstring の「v2.1.80+ injects」の一節、描画文字列 `🤖 {model} · 5h {five} · 7d {week}`、エラー文字列、`fmt_window` が同一行番号で一致)。今日 15:19 の注入で `~/.claude/statusline.py` として着地し、commit 9e22236 が `harness/quota/` へ畳んだ。

- あなたの版は upstream のバグを直している。upstream は window をスロットで決め打ち(`Codex 5h {primary} · 7d {secondary}`)。実データでは `primary.window_minutes = 10080`(7日)、`secondary = null` なので、upstream は7日窓を「5h」と表示して3重に間違う。`quota_common.py:127-133` は幅で選ぶので正しい。
- 台帳2本が出自を記録していない。`2026-07-15-anywhere-agents-removal.md` は statusLine を「温存」と書いて中身の出自に触れず、`2026-07-15-statusline-consolidation.md` は57行の逐語コピーを内部重複と読んでいる。訂正が要る。

### 最大の教訓は、取り込むものではなく避けるもの

anywhere-agents の `pack-architecture.md` は存在しない。20ファイルから45回、行番号つきで規範仕様として引用されているのに、repo のどこにも無い。結果として、三方針の更新モデル・drift 記録・apply/skip/fail の判定表の全体が、既定構成が決して通らないコードパスに配線されている。誰も気づいていない。照合しに行ける仕様がそこに無いから。

行レベルのコメントは世界最高水準で、設計レベルで錨を失っている。四役ガバナンス(decisions を repo 内に append-only で置く)が防いでいるのは、まさにこの事故。

### 決着(2026-07-15)

- 公開の意図は無い。他人がいない。よって配布機構は全部不要で、Apache-2.0 の帰属も法的義務ではない。取り込みは上の2件だけ。
- 出典索引の役を四役に足す。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけ。改変内容は書かない ── git が持っているうえ、書けば更新漏れで索引が嘘をつき始める。source は後から変わらないので書き捨てで永久に真。
- 置き場は `_dev`。gitignore だが Google Drive で全 PC に配る前提なので届く。git の「消してもやり直せる」性質は得られないと承知の上での判断。
- `env` と `statusLine` を宣言に載せる。`permissions` と UI が書く項目は載せない。防止ではなく検出時間の話 ── 今日は40分無言だった。
- per-user ロックは Deferred。頻度が低い。

計画は `_dev/plan/anywhere-agents-absorption.md`。

---

## 旧: Q1 agent-harness を公開する意図はあるか(決着済み)

上の取捨は全部「単体利用・他人がいない」という前提に乗っている。この前提が外れると線が動く。

- 公開しない: 上の結論のまま。配布機構(選択解決器・auth チェーン・hosts 指定・pack 形式)は全部不要。Apache-2.0 の帰属表示は形式的な整理にとどまる。
- 公開する: 「利用者が未知である」ことに関する機構が一気に要る。owners refcount も per-user ロックも意味を持ち直す。そして `harness/quota/` の Apache-2.0 由来コードの帰属表示は、形式ではなく義務になる。
- まだ決めていない: (a) の線で進め、公開を決めた時点で再度この木を開く。

判断材料として1つ。今日 `/private/tmp/agent-harness-research-20260715/` に競合28個をクローンしている。個人用の道具を作るのに競合28個は調べない。**これは私の見立てだが**、公開を視野に入れているように見える。ここは事実で答えられないので訊いている。

## Q2: settings.json をどこまで agent-harness の宣言に載せるか

今日、他人のテンプレが `env` / `permissions` / `statusLine` に着地して40分気づかなかった。原因は、agent-harness が hook しか宣言していないこと(`harness/config/hooks.toml` は personal-ops 1本のみ)。宣言していない領域は、誰が書いても検出できない。

- 現状維持(hook だけ宣言): 同じ事故がまた起きて、また気づかない。
- env と statusLine も載せる: この2つは機構であって、Claude Code の UI が書く項目ではない。宣言すれば `audit` が drift として検出できる。
- permissions も含めて settings.json 全体を載せる: 検出範囲は最大になるが、Claude Code 自身が書く項目とぶつかる。`theme` / `effortLevel` / `skillOverrides` は UI が常時書き換えるし、permissions も「常に許可」を押すと `allow` に追記される。丸ごと所有すると UI と綱引きになる。

**これは私の見立てだが**、env と statusLine を載せる案を推す。機構だけを宣言に載せ、UI が書く領域には手を出さない線が引ける。permissions は今日の事故の当事者だが、UI が書く領域と重なるので分けて考えたい。

## Q3: 他人のコードを取り込む時の規約をどうするか

今日の statusline は事故として入り、台帳2本が native と記録した。今後「吸収しまくる」なら、事故ではなく手続きとして通す規約が要る。

- 取り込まない(原理だけ読んで自分で書く): 今の `harness/quota/` は違反状態になるので、書き直すか下の案へ移す。ただしあなたの版は既に upstream のバグを直しているので、書き直しは劣化のリスクがある。
- 取り込むが手続きを義務にする: 置き場を決め、帰属表示を付け、ADR に出自と改変点を書く。今日の quota 2ファイルもそこへ移す。
- 都度判断: 今日と同じことが起きる。

**これは私の見立てだが**、手続きを義務にする案を推す。ただし Q1 の答えで重みが変わる。公開しないなら形式的な整理、公開するなら法的な義務。
