# anywhere-agents からの取り込みと、出典索引の役

現況: 完了。Task 1-4 は `a407a48` `d5a4ddd` `f64df02` `1446b21`、最終レビューの blocked を受けた修正が `1ad4982` `acc54b7` `93d0d40` `5692c79` `8122921` `62c6d1d`。Deferred の per-user ロックだけが未着手。

## 目的

外部から来たものが、後から辿れる状態になる。そして `~/.claude` の機構が書き換わったら `audit` が気づく。

取り込みそのものは小さい。探索の結論は「候補の大半は agent-harness が既に別の形で持っていた」だった(symlink 配布なので手編集は git が捕まえる・merkle ハッシュは skillctl にある・生成物マーカーもある)。残ったのはバイト上限テスト1件と、機構の宣言範囲の拡張1件。

## 触ってはいけない線

- `~/.claude/settings.json` の `permissions` には手を出さない。21件のままにする(間引きは owner の手で通す別件・self-modification ガードが正しく止めている)。
- 他セッターの WIP を巻き込まない。作業ツリーには `scripts/harnessctl.py` / `skills/ivy/*` / `harness/quota/` の未 commit 変更がある。commit は自分が触ったパスだけを pathspec で切る。
- `~/.claude` 側の8件の typechange には触らない。移行が飛行中。
- `harnessctl probe` は ok のまま、`audit` は drift 無しのまま。
- statusline の実挙動を壊さない。Codex の window 選択は実データで正しさを確認済み(`primary.window_minutes = 10080` / `secondary = null` を幅で選べている)。
- `harness/global/CLAUDE.md` は `~/.claude/CLAUDE.md` の symlink 先。編集したら Codex 面を焼き直す必要がある。

## 受け入れ基準

- 出典索引に今日の2件(anywhere-agents からの借用・競合28個の調査と不採用)が入っている。
- `harness/quota/statusline.py` と `agent-quota.py` の先頭に出自の1行がある。
- 台帳2本が出自を正しく記録している(`anywhere-agents-removal` と `statusline-consolidation`)。
- `env` と `statusLine` を手で書き換えると `harnessctl audit` が drift として報告する。実際に書き換えて確かめ、元に戻す。
- 生成 config が上限を超えたらテストが落ちる。実際に膨らませて落ちることを確かめ、元に戻す。
- 既存テストが全部緑。

## 段階

### Task 1: 出典索引の役を立てる

すること:
- `harness/global/CLAUDE.md` の「Documentation governance」に役を1つ足す。書くのは「何を・どこから」と「借りたか/見送ったか」の2つだけ。改変内容は書かない(git が持っているうえ、書くと更新漏れで索引が嘘をつき始める)。置き場は repo ごとに決めてよい(既存の四役の書き方と同じ)。
- agent-harness の置き場は `_dev/sources.md`。owner の判断(Google Drive で全 PC に配る前提なので gitignore でも届く)。
- 今日の2件を種として入れる。
- `render_harness.py` を走らせて Codex 面(`harness/generated/AGENTS.md`)を焼き直す。

確かめ方: `harness/generated/AGENTS.md` に追記が反映されている。`harnessctl probe` が ok。

うまくいかない時の代替:
- 焼き直しで生成物が想定外に変わったら、`git diff harness/generated/` を読んで、追記以外の差分が出ていないか確認する。追記以外が動いていたら、それは別の未 commit 変更が混ざった証拠なので、その差分は戻して追記だけを残す。
- global md の該当節が別セッションに編集されていたら、自分のハンクだけを stage する(bundle しない)。

### Task 2: 借りたものに出自を書き、台帳を訂正する

すること:
- `harness/quota/statusline.py` と `harness/quota/agent-quota.py` の先頭に1行。`# Derived from github.com/yzhao062/anywhere-agents (Apache-2.0)`。改変内容は書かない。
- `_dev/archive/decisions/2026-07-15-anywhere-agents-removal.md` に追記。statusLine を温存したと書いたが、その中身が Apache-2.0 派生である事実に触れていなかった点を訂正する(追記のみ・過去の記述は書き換えない)。
- `_dev/archive/decisions/2026-07-15-statusline-consolidation.md` に追記。57行の逐語コピーを内部重複と読んだが、実際は upstream からの継承だった点を訂正する。あわせて、こちらの版が upstream のバグ(window をスロットで決め打ちし、7日窓を 5h と表示する)を直している事実を記録する。

確かめ方: `python3 harness/quota/statusline.py` に `{}` を流して従来どおり描画される(先頭行の追加が壊していない)。

うまんくいかない時の代替:
- decisions が append-only の役なので、既存の記述は絶対に書き換えない。訂正は必ず新しい日付節の追記として書く。
- `statusline-consolidation.md` が別セッションに更新されていたら、その内容を読んでから追記する(相手が既に出自に気づいていれば、二重に書かない)。

### Task 3: env と statusLine を宣言に載せる

すること:
- `harness/config/` に、`env` と `statusLine` の宣言を足す(今は `hooks.toml` に hook しかない)。
- `harnessctl` の merge と audit が、その2つを管理対象として見るようにする。識別は既存の `AGENT_HARNESS_HOOK=` marker と同じ思想で、他人の項目は保存する。
- `permissions` と UI が書く項目(`theme` / `effortLevel` / `model` / `skillOverrides`)は対象外。UI が常時書き換えるので所有すると綱引きになる。
- `env` は今 空(削除済み)なので、宣言する中身も空。「空であるべき」を宣言することになる。

確かめ方: `~/.claude/settings.json` に `env` を手で足す → `audit` が drift を報告する → 消す → ok に戻る。実際にやる。

うまくいかない時の代替:
- `env` を「空を宣言する」形が既存の merge ロジックと噛み合わなければ、`statusLine` だけ先に載せて `env` は段階を分ける。検出したい事故(今日の env 注入)は両方で起きたが、片方でも検出できれば無言の40分は消える。
- 既存の20テストが落ちたら、落ちたテストが守っている契約を読んでから直す。テストを緩める方向には倒さない。

### Task 4: context 肥大のバイト上限テスト

すること:
- `tests/` に1本足す。生成される全 agent 向け config(`harness/generated/AGENTS.md` と `harness/global/CLAUDE.md`)のバイト数を測り、上限超過で落とす。
- 上限は 16KB。現状は 11.9KB と 10.7KB。upstream の 75KB は向こうの肥満(43.9KB)に合わせた数字なので採らない。
- 理由をテストの docstring に書く。AGENTS.md の1バイトは全セッションの context に永久に課税される。価値は今の数字ではなく、静かに太るのを止めること。

確かめ方: ファイルを一時的に 16KB 超まで膨らませてテストが落ちることを確認し、戻して緑に戻す。

うまくいかない時の代替:
- 段階1の追記で 16KB に近づいてしまったら、上限を上げるのではなく、追記を短くする。上限を追記に合わせて動かすとゲートの意味が消える。
- 測る対象の解決が面倒なら、`registry.toml` や `render_harness.py` が既に持っているパス定義を使う。パスを二重に書かない。

## Deferred

- per-user ロック。`harnessctl` にロックが無く、同時 install が `~/.claude/settings.json` を両方から書きうる。頻度が低いので後回し [owner が同時 install を実際に踏んだ時]。
