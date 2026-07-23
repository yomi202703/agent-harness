# personal-ops (stream) 撤収 実装計画

目的: stream が `~/personal-ops` へ新規に書くことを止め、既存データは消さずに読める状態で残し、生きている self-model と self-harness を一切壊さない。

方式: 収集を止める、凍結境界を引く、skill 面を撤去する、の3段。各段は独立に検証でき、前段が終わっていなくても後段の受け入れ条件が変わらない形に切ってある。データ削除は一切しない。撤収は revert 可能な範囲に収め、消す操作は plist の unload と settings.json からの hook 削除だけに限る。

書式について: 上位の Output style 規約に従い `**` 強調を使わない。grill-plan の定型キー名 (目的 / 方式 / 対象 / Interfaces / Acceptance / Validation / うまくいかない時) はそのまま維持している。

## Global Constraints

- データを削除しない。`~/personal-ops` 配下のファイルは1つも消さない。凍結とは「新規書き込みを止める」ことであって chmod でも rm でもない。
- self-model の書き込み先 `~/personal-ops/30-reviews/self-model/` を止めない。凍結対象に含めない。
- self-harness の書き込み先 `~/personal-ops/90-system/harness/` を止めない。凍結対象に含めない。
- 残す LaunchAgent: `com.ivymee.personal-ops-self-model.daily.plist`, `com.ivymee.personal-ops-self-model.weekly.plist`, `com.ivymee.personal-ops-self-model.chatgpt.plist`, `com.ivymee.personal-ops-self-harness.daily.plist`。この4つには触れない。
- 止める LaunchAgent は `com.ivymee.personal-ops-stream.daily.plist` の1つだけ。
- `~/.claude` は並行セッションが同じ木を共有する。`settings.json` を編集する直前に必ず読み直し、自分が読んだ内容と一致することを確認してから書く。
- `~/.local/share/personal-ops-telemetry` は `~/personal-ops` の外にある raw telemetry。この計画では触れない (消さない・移さない)。
- ガバナンス文書は英語、この計画文書と会話は日本語。
- `packages/personal-ops-skill` という package 名は self-model と self-harness を抱えたまま残る。改名はこの計画の範囲外。

## Phase 1: 収集を止める

対象:
- modify: `~/.claude/settings.json` (stream の hook 5件を削除)
- modify: `~/Library/LaunchAgents/com.ivymee.personal-ops-stream.daily.plist` (unload して削除)
- create: なし
- test: なし (実挙動で検証する)

削除する hook は、`settings.json` 内で command に
`packages/personal-ops-skill/skills/stream/scripts/hook_collect.py` を含む 5 エントリ。
現在の登録は `--event Notification` / `SessionEnd` / `SessionStart` / `Stop` / `UserPromptSubmit` の5種。
`SubagentStart` と `SubagentStop` は `hook_collect.py` が受け付けるが settings.json には登録されていないので、削除対象に含まれない。

`launchctl unload ~/Library/LaunchAgents/com.ivymee.personal-ops-stream.daily.plist` を実行してから plist を削除する。unload せずに削除すると次回ログインまで走り続ける。

Interfaces:
- Consumes: なし (この phase が起点)
- Produces: `~/personal-ops/00-inbox/pending/` に新規 shard が増えない状態。Phase 2 はこれを前提に凍結境界を引く

Acceptance: 新しい Claude Code セッションを1つ開いて何か1 turn 回した後、`00-inbox/pending/` 配下のファイル数と各ファイルの行数が、開く前と完全に一致すること。さらにセッション開始時の `personal-ops: ... pending source shard(s)` という通知が出ないこと。

Validation:
```bash
# 事前
find ~/personal-ops/00-inbox/pending -name '*.jsonl' | wc -l
find ~/personal-ops/00-inbox/pending -name '*.jsonl' -exec wc -l {} + | tail -1
# 新しいセッションを開いて 1 turn 回す
# 事後: 上と同じ2コマンドを実行し、両方の出力が一致すること
launchctl list | grep personal-ops
# expected: self-model の3つと self-harness の1つだけが出て、stream が出ないこと
```

うまくいかない時:
- `settings.json` を読み直した内容が自分の記憶と違う場合 (並行セッションが編集した): 自分の変更を捨て、読み直した最新版に対して stream の5 hook だけを削る操作をやり直す。差分を上書きしない。
- `launchctl unload` が `Could not find specified service` で失敗する場合: 既に unload 済みなので、plist の削除だけ進める。失敗として扱わない。
- `settings.json` が JSON として壊れた場合: `git -C ~/.claude diff settings.json` で差分を見て revert する。`~/.claude` が git 管理下なので復元可能。
- 削除後もセッション開始時に personal-ops 由来の通知が出る場合: 通知元が settings.json ではなく別の hook 定義 (プロジェクト側 `.claude/settings.json` など) にある。`grep -rn hook_collect ~/.claude ~/personal-ops/.claude 2>/dev/null` で発生源を特定してから同じ手順で削る。

## Phase 2: 凍結境界を引く

対象:
- create: `~/personal-ops/FROZEN.md`
- modify: `~/personal-ops/CLAUDE.md` (read contract を凍結後の実態に合わせる)
- modify: `~/personal-ops/STATUS.md` (凍結状態を書く)
- test: なし

凍結する (stream の持ち分、新規書き込み無し):
`00-inbox/`, `10-ideas/`, `20-work/`, `30-reviews/daily/`, `30-reviews/weekly/`, `30-reviews/coaching/`, `30-reviews/patterns/`, `40-investigations/`, `90-system/decisions/`, `INDEX.md`

凍結しない (生きている書き手):
`30-reviews/self-model/` (self-model が書く), `90-system/harness/` (self-harness が書く)

`FROZEN.md` に書く内容: 凍結日 (2026-07-23)、凍結した path の一覧、凍結しない path の一覧とその所有 skill 名、「読み取り専用。削除されていない。新規書き込みのみ停止」の一文、決定文書へのリンク。

Interfaces:
- Consumes: Phase 1 が作った「新規 shard が増えない状態」
- Produces: `~/personal-ops/FROZEN.md`。Phase 3 の decisions 記録がこの path を参照する

Acceptance: `FROZEN.md` を読んだだけで、どの path が凍結され、どの path になぜ生きた書き手がいるかが分かること。かつ self-model と self-harness の定期実行が凍結後も正常に書けること。

Validation:
```bash
python3 ~/harness/agent-harness/packages/personal-ops-skill/skills/self-harness/scripts/self_harness.py run
# expected: エラー終了しない。90-system/harness/ 配下の mtime が更新される
ls -la ~/personal-ops/90-system/harness/
python3 ~/harness/agent-harness/packages/personal-ops-skill/skills/self-model/scripts/self_model_automation.py --date 2026-07-23 daily
# expected: エラー終了しない。30-reviews/self-model/ 配下に書ける
ls -la ~/personal-ops/30-reviews/self-model/
```

うまくいかない時:
- self-model か self-harness の実行が `~/personal-ops` 側の欠落で失敗する場合: 失敗したのは凍結ではなく Phase 1 で消した何かへの依存。失敗メッセージが名指しする path を凍結対象から外し、`FROZEN.md` の「凍結しない」節にその path と依存元 skill を追記する。hook は戻さない。
- self-model の実行が `history.jsonl` 側の理由で失敗する場合: 凍結と無関係なので、この phase の失敗として扱わない。`FROZEN.md` に「self-model の定期実行は別要因で未検証」と明記して次へ進む。
- `30-reviews/coaching/` や `30-reviews/patterns/` に生きた書き手が見つかった場合: 凍結一覧から外して「凍結しない」へ移す。判断材料は `grep -rn "30-reviews/coaching\|30-reviews/patterns" ~/harness/agent-harness/packages/personal-ops-skill/skills/` の結果。

## Phase 3: skill 面を撤去し、判断を記録する

対象:
- delete: `~/.claude/skills/stream` (symlink), `~/.claude/skills/personal-ops` (symlink)
- delete: `packages/personal-ops-skill/skills/stream/`, `packages/personal-ops-skill/skills/personal-ops/`
- create: `packages/personal-ops-skill/docs/decisions/2026-07-23-retire-stream.md`
- modify: `packages/personal-ops-skill/docs/TODO.md`, `packages/personal-ops-skill/docs/STATUS.md`
- modify: `packages/personal-ops-skill/skills/self-model/SKILL.md` (手順 9 の受け渡し先)
- modify: `packages/personal-ops-skill/skills/self-harness/SKILL.md` (末尾の3者所有境界)
- move: `docs/grill/stream-necessity.md` → `docs/archive/grill/stream-necessity.md`

self-model の SKILL.md 手順 9 は現在「改善が求められたら supported feature と不確実性を stream の investigation に渡せ。ここで介入を作るな」と書いている。渡し先が消えるので、手順 9 を削除し、self-model は feature の発見と反証までを持ち行動介入は提案しない、と書き換える。

self-harness の SKILL.md 末尾は現在「self-harness が軌跡の証拠基盤を持つ。self-model が利用者傾向の推論を持つ。stream が investigation ルートを通じて行動推奨を持つ」と3者で書かれている。stream の節を削り2者にする。

TODO.md の Active 5件のうち、stream の forward-test を指す2件 (`Forward-test stream capture, wall, promote, decision, and daily-review routes`、`Forward-test the 03:00 stream LaunchAgent, late-delta review update, and one-time SessionStart notice`) を削除する。完了ではなく撤回なので、理由は decisions に書き TODO には残さない。

Interfaces:
- Consumes: Phase 2 が作った `~/personal-ops/FROZEN.md`
- Produces: なし (終端)

Acceptance: `stream` と `personal-ops` が skill 一覧に出なくなり、self-model と self-harness の SKILL.md に stream への参照が1つも残っていないこと。決定文書が、撤収理由を「4機能それぞれの重複先」の形で記録していること。

Validation:
```bash
ls ~/.claude/skills/ | grep -E '^(stream|personal-ops)$'
# expected: 何も出力されない (exit 1)
grep -rn "stream" ~/harness/agent-harness/packages/personal-ops-skill/skills/self-model/SKILL.md ~/harness/agent-harness/packages/personal-ops-skill/skills/self-harness/SKILL.md
# expected: 何も出力されない
ls ~/harness/agent-harness/packages/personal-ops-skill/docs/archive/grill/stream-necessity.md
# expected: path が存在する
```

うまくいかない時:
- self-harness のコードが `stream` を文字列として参照している場合 (`MEASURE_STREAM_AUTOROUTE` など): SKILL.md の散文からは消すが、コード内の定数名と過去の decisions 記録は残す。あれは stream の自動ルーティングを測った履歴であって、stream への依存ではない。grep の期待値を `SKILL.md` の2ファイルに限定しているのはこのため。
- self-model か self-harness が `skills/stream/scripts/` の python を import している場合: 削除すると壊れる。`grep -rn "from stream\|import personal_ops\|import attention_events" packages/personal-ops-skill/skills/self-model packages/personal-ops-skill/skills/self-harness` で確認し、1件でも出たら該当 script のみ `skills/_retired/` へ移して import path を維持する。skills/stream の削除自体は進める。
- `~/.claude/skills/stream` が symlink ではなく実体ディレクトリだった場合: package 側を消す前に実体の中身が package と同一であることを `diff -rq` で確認し、一致したら symlink 扱いで消す。一致しなければ削除を中止し、差分を decisions に記録して owner に戻す。

## この計画が扱わないこと

- openclaw への移送。openclaw は未インストールで、外部の Claude Code セッションを観測できるかも未確認。別の調査結果を待って別計画にする。撤収はこれに依存しない。
- `packages/personal-ops-skill` の package 改名。
- `~/.local/share/personal-ops-telemetry` の raw telemetry の扱い。
