# 計画: Tabby から cmux へ移行し、自作 Tabby プラグインを退役させる

問い木: `_dev/archive/grill/cmux-migration.md`(決着済み。Q1 = 案B「Windows で Tabby を使う予定は無い」)。

## 目的(生む変化)

注意インジケータと日本語 IME 修正が、自作コードゼロで手に入る。1119 行の自作プラグインと19本の不具合台帳、および harnessctl / hooks.toml / README / WINDOWS / transplant に張った Tabby 配線が、repo から消える。

## スコープ確定(問い木より)

- 自作3プラグインは全廃。ime-fix と scroll-fix は Electron + xterm.js の不具合への当て木なので、ネイティブ実装では存在理由が消える。インジケータ本体は cmux の標準通知で置き換える。
- フックの登録レーン(`harness/config/hooks.toml`)は残し、フック本体の中身だけ `cmux notify` へ差し替える。`~/.tabby-claude-state` のペイン pid 方式は廃止。
- Windows の Tabby 経路は退役する(案B)。git 履歴と、凍結済みの元 repo `yomi202703/tabby-claude-status` に残るので復元可能。
- ターミナル設定は harnessctl の管理下に入れない。transplant の capture 対象に `~/.config/cmux/cmux.json` と `~/.config/ghostty/config` を足すだけ(Tabby の `config.yaml` と同格の扱い)。

## 触ってはいけない線

- `~/.claude/settings.json` を手書きしない。この repo では settings.json は hooks.toml から生成されるため、手書きは次の render で黙って消える(hooks.toml L36-40 に、過去まさにそれで登録が消えた記録がある)。フックの宣言は必ず hooks.toml 経由。
  実測(2026-07-19): Claude Code についてはこの衝突は起きない。cmux は `cmux-claude-wrapper` が起動時に `--settings` オーバーレイを渡す方式で、settings.json を書かない(wrapper 内で settings.json に触れるのは L884 のコメント1行だけ)。`CLAUDE_CONFIG_DIR` も既に設定済みの時だけ正規化する実装で、未設定なら `$HOME/.claude` のまま。ユーザー自身の `--settings` も保存して尊重する。
- `cmux hooks setup` を引数なしで実行しない。PATH 上の全エージェントに hook を仕込むため、codex を巻き込む。cmux の codex 統合は `~/.codex/hooks.json` と `~/.codex/config.toml` を書くが、この2つはどちらも harnessctl の管理下(`scripts/harnessctl.py` L265 / L496)なので、install と cmux が互いを上書きし合う。Claude Code は wrapper 方式で hooks setup の対象外なので、そもそも実行する理由が無い。
- Phase 3 の検証が終わるまで Tabby をアンインストールしない。Tabby グローも生かしたまま並行させる(Phase 2 の二重発火で担保)。
- 検証が通る前に repo の Tabby 配線を削らない。Phase 4 は Phase 3 の合格が前提。
- 他セッションの dirty を巻き込まない。現在 `design/README.md`・`design/registers.css`・`design/extract_palette.py`・`docs/STATUS.md`・`docs/TODO.md`・`harness/global/reference/visual-design.md` が dirty。commit は必ず明示パス指定で行い、パス指定なしの `git commit -a` はしない。
- transplant の capture/restore を壊したまま放置しない。Tabby 参照の除去と cmux 参照の追加は同じ変更に含める。
- 元 repo `~/Projects/tabby-claude-status`(履歴凍結先)は消さない。

## 受け入れ基準(目に見える形)

- cmux 上で Claude Code が許可待ち / 完了になった時、該当ワークスペースのタブが光り、そのワークスペースを開くと消える。
- 日本語入力が二重にならず、行の途中で入力が詰まらない(ime-fix 無しで)。
- Claude Code の出力でスクロールバックが跳ねない(scroll-fix 無しで)。
- `harnessctl install` 後に生成された `settings.json` が、cmux 通知フックの登録を保持している(render をもう一度回しても消えない)。
- `python3 -m pytest tests -q` が green。`harnessctl probe` がフックを missing と報告しない。
- Phase 4 完了後: `grep -ri tabby` が repo から消える(履歴凍結の言及を除く)。`packages/tabby-claude-status/` が無い。TODO の Tabby 項目2本が消えている。
- `_dev/plan/cmux-migration.md` から TODO へ残タスクが切り出され、決着が decisions に1本入る。

## 段階

### Phase 0: チェックポイント ── 完了(2026-07-19)

結果: ブランチ `migrate-agent-skills`。dirty は design 系6ファイルのみで自分の作業と分離できる。移行前のグローは生きている(`~/.tabby-claude-state/694` に旗が出ていた)。`~/.local/bin/tabby-claude-hook` は repo への symlink で、実体を scratchpad へ退避済み。

- すること: 作業ブランチを確認(現 `migrate-agent-skills`)。現在の dirty(design 系6ファイル)を自分の作業と分離できることを確認。現行のグローが生きていることを1回確認しておく(移行前の基準線 ── `~/.tabby-claude-state` に旗が出て消えるのを見る)。`~/.local/bin/tabby-claude-hook` の現物を退避コピー。
- 確かめ方: `git status` に自分が作る予定の無い変更が増えていない。Tabby でグローが光って消える。退避コピーが在る。
- うまくいかない時の代替: 移行前のグローが既に壊れているなら、それは移行とは別の不具合。基準線が取れないだけなので直さず先へ進み、TODO へ1本切り出す(cmux 側が動けば結果的に不要になる)。

### Phase 1: cmux を入れて素で日常業務が回るか見る ── 導入完了・観察は owner 待ち(2026-07-19)

結果: `brew install --cask cmux` で 0.64.19 を導入(`/Applications/cmux.app`、CLI は `/opt/homebrew/bin/cmux`)。`~/.config/ghostty/config` は既に owner が作り込んだものが在り、cmux はこれをそのまま読む(テーマ Catppuccin Mocha・JetBrains Mono・分割キーバインドなど)ので新規作成は不要だった。`~/.config/cmux/cmux.json` は初回起動時にテンプレートが生成され、全項目がコメントアウト = 全部デフォルト。
残りは owner の実利用による観察のみ(IME 二重化・スクロール跳ねが本当に消えているか)。

- すること: cmux を導入し、`~/.config/ghostty/config` を用意(フォント・テーマ・カーソルは cmux がここから読む)。プラグイン相当の機能は一切足さず、Claude Code を数セッション回す。特に、廃止予定の2つが本当に不要かを確かめる ── 日本語入力の二重化とコンポジション詰まり、および Claude Code 出力時のスクロールバック跳ね。
- 確かめ方: 受け入れ基準の IME 項とスクロール項が満たされる。ワークスペース/分割ペインで普段の作業ができる。
- うまくいかない時の代替:
  - (a) IME に不具合が出た場合 ── まず `~/.config/ghostty/config` と cmux の設定で回避できるか探す。設定で消せなければ cmux/Ghostty の issue を確認し、既知なら回避策を採る。未知なら報告して Phase 3 の判定材料にする(自作プラグインの移植はしない ── ネイティブ側で直すべき問題)。
  - (b) スクロール跳ねが出た場合 ── 原因は `\x1b[3J` なので、cmux 側の挙動を確認。設定で消せなければ同じく Phase 3 の判定材料に回す。
  - (c) どちらも致命的で設定で消せない場合 ── Phase 2 へ進まず、この計画を一旦止めて問いを鍛える段へ戻す(移行の前提が崩れているため)。

### Phase 2: 注意インジケータを cmux へ載せ替える ── 変更不要と判明(2026-07-19)

計画時の想定(フック本体を書き換えて `cmux notify` を二重発火させる)は不要だった。実測で分かったことを先に置く:

- cmux は Claude Code を専用の `cmux-claude-wrapper` 経由で扱い、起動時に `--settings` オーバーレイを渡して統合する。`cmux hooks setup` の対象エージェント一覧に Claude Code は含まれない(wrapper 方式のため)。
- `automation.claudeCodeIntegration` はデフォルト `true`。`notifications.unreadPaneRing` / `paneFlash` / `reorderOnNotification` も全てデフォルト `true`。生成された `cmux.json` は全項目コメントアウト = 全部デフォルトなので、設定変更はゼロ。
- 帰属はソケット接続元プロセスで決まる。`automation.socketControlMode` のデフォルトが `cmuxOnly` で、cmux の外から `cmux notify` を叩くと `Access denied — only processes started inside cmux can connect` で拒否される(Tabby から実行して確認済み)。裏を返せば、ペイン内で走る Claude Code は自分のサーフェスへ正しく帰属する。
- 自作フックが OSC を吐く案は採れない。cmux は hook 統合済みエージェントが走るサーフェスでは生の OSC 通知を抑制する。

結論: 既存の `tabby-claude-hook` は一切触らない。Tabby グローはそのまま生き、cmux 側はネイティブ統合が独立に動くので、二重発火の細工なしで並行運用が成立する。Phase 2 の成果物はゼロ変更 = revert すべきものも無い。

- 確かめ方(owner の実利用で): cmux で Claude Code が許可待ち / 完了になった時、該当ワークスペースのタブが光り、そのワークスペースを開くと消える。同時に Tabby 側のグローも従来どおり動く。
- うまくいかない時の代替:
  - (a) ネイティブ統合が光らない ── まず Settings > Automation で Claude Code integration が有効か確認。無効なら有効化するだけ。
  - (b) それでも光らない ── `~/.cmuxterm/events.jsonl` を見てフックイベントが記録されているか確認する。記録が無ければ wrapper が使われていない(cmux の外から `claude` を起動している等)。
  - (c) wrapper 方式が使えないと判明した場合のみ、当初案に戻る ── `packages/tabby-claude-status/hooks/tabby-claude-hook` に `cmux notify ... >/dev/null 2>&1 || true` を足して二重発火にする。ただし OSC 抑制の対象外であることを先に確かめる。

### Phase 3: 並行運用して判定する

- すること: cmux を日常の主ターミナルとして一定期間(目安1〜2週間)使い、受け入れ基準の実測項(通知・IME・スクロール)を満たすか見る。Tabby はアンインストールせず残す。
- 確かめ方: 受け入れ基準の実測3項が期間を通して満たされる。cmux に戻れない致命的な欠落が出ていない。
- うまくいかない時の代替:
  - (a) 合格 ── Phase 4 へ進む。
  - (b) 一部不合格だが回避可能 ── 回避策を計画に書き足し、Phase 4 の範囲を狭める(例: Tabby を fallback として repo に残しつつ、フックだけ両対応で確定させる)。
  - (c) 致命的に不合格 ── Phase 2 のフック変更を revert し(git 追跡済みなので機械的に戻せる)、Tabby に戻る。判明した理由を decisions へ1本残し、この計画を凍結する。この判断は元に戻せるので、人に訊かず実行側で決めてよい。

### Phase 4: Tabby 資産を退役させる

Phase 3 が (a) 合格の時だけ実行する。

- すること:
  - フック本体を cmux 専用に整理し(状態ファイル書き込みを削除)、`claude-attention-hook` へ改名。パスが焼かれている4箇所を同時に直す ── `scripts/harnessctl.py` の `SurfaceEntry`(L272 付近)、`harness/config/hooks.toml` の `external_script`、README、transplant。改名後に `harnessctl install --replace` を回し、旧 `$HOME/.local/bin/tabby-claude-hook` を retire する。フック本体の置き場も `packages/tabby-claude-status/hooks/` から harness 側(例 `harness/scripts/`)へ移す。
  - `packages/tabby-claude-status/` を削除(git 履歴と元 repo に残る)。`.gitignore` の除外行も除去。
  - README の「Tabby plugins」節と WINDOWS.md の「Tabby プラグイン」節を削除し、cmux/Ghostty の記述に置き換える。
  - transplant を更新 ── `scripts/capture.sh` の Tabby 取り込みを cmux/Ghostty 設定へ差し替え、`restore_mac.sh` を同様に、`restore_win.ps1` から Tabby 経路を除去、`reference/scope.md` と `reference/windows.md` と `SKILL.md` と `CLAUDE.md` の記述を更新。
  - TODO の Tabby 項目2本(「hook を Tabby マシンへ scope」「scroll-fix を upstream するか捨てる」)を削除。STATUS を更新。decisions に1本(移行の判断・Q1 の決着・自作3プラグイン全廃の理由・cmux の公式 settings.json 手順を採らない理由)。
  - `_dev/grill/cmux-migration.md` を `_dev/archive/grill/` へ移す。
- 確かめ方: `grep -ri tabby` が repo から消える(履歴凍結の言及を除く)。`pytest tests -q` green。`harnessctl install --replace --dry-run` が新フック名を LINK として出す。`harnessctl probe` がフックを missing と報告しない。`capture.sh` の tarball に cmux/Ghostty 設定が入り Tabby 設定が入らない。cmux のグローが引き続き動く。
- うまくいかない時の代替:
  - (a) フック改名で `harnessctl probe` が旧パスを missing 扱いする ── `install --replace --retire-legacy` で旧 symlink を明示的に retire する。それでも残るなら手で `$HOME/.local/bin/tabby-claude-hook` を削除する(自分が作ったものなので戻せる)。
  - (b) tests が Tabby 前提のアサーションで落ちる ── `tests/test_harnessctl.py`・`tests/test_render_harness.py`・`tests/test_e2e_harness.py` に Tabby 参照があるので、同じ変更でアサーションを新名へ更新する。
  - (c) 改名の影響範囲が想定より広い ── 改名を切り離して Phase 5 へ送り、Phase 4 は削除と文書更新だけで閉じる(旧名のまま動く状態は無害)。
  - (d) commit が他セッションの dirty を巻き込みそう ── 明示パス指定で stage する。巻き込み禁止は上の「触ってはいけない線」の通り。

## 順序と並行

- Phase 0 → 1 → 2 → 3 → 4 は直列。Phase 3 の判定が Phase 4 の前提になるため飛ばせない。
- Phase 1 の中で IME 検証とスクロール検証は並行してよい(どちらも同じ日常利用の観察)。
- Phase 4 の内部は並行可 ── フック改名(harnessctl + hooks.toml + tests)と、文書更新(README/WINDOWS)と、transplant 更新は互いに独立。ただし commit は1本にまとめる。
