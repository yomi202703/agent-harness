# 常時稼働ホストへの移行: 調査記録 (2026-07-28)

この文書は 2026-07-28 のセッションで確認した事実の記録。判断は含まない。
未整理の一次出力は同セッションの `scratchpad/research/*.out` にある。

保存先は暫定でスクラップパッド。agent-harness の `_dev/plan/` 配下へ移すこと。

## 0. 解こうとしている問題

MacBook Air の上でエージェント群を走らせているため、蓋を閉じると作業が止まる。
本人の申告で同時5本前後。firstmate 側の記録では 7/26 に59件、7/25 に34件のタスクを捌いた日がある。
海外に数週間出るため、その間も動き続け、スマホから状態を見られる形にしたい。

原因は仕組みではなく置き場所。プロセスがノートPCの CPU 上にあるから、ノートPCを閉じると眠る。

## 1. 現状の棚卸し（実測）

### 実行環境

- ターミナルは WezTerm。セッション多重化は Herdr 0.7.5
- firstmate の `config/backend` は `herdr`。走行中タスクの記録も全て `backend=herdr`
- このセッション自体が Herdr 内で動作（`HERDR_ENV=1`, `HERDR_PANE_ID=w1B:p1`）
- `config/crew-harness` は未設定 = 乗組員も claude で起動する。captain.md の「grok を既定に」という方針が実装されていない
- Tabby は使用終了（`tabby-claude-status` は過去の環境）

### リポジトリの危険な状態

remote を一つも持たない（このMacのディスク1枚にしか存在しない）:

- MSprimary, TDF, pdftomd, personal-recommender, recall

未 push が溜まっているもの:

- ivy: main が origin より 117 コミット先行、未コミット変更あり
- agent-harness: search-methods が 59 先行 44 遅れで分岐、未コミット変更あり
- lab_akatsuki_pipeline: main が 2 先行
- MSprimary: 実作業は `feat/business-app-mock`（最終コミット 7/27）。firstmate 側のクローンには存在しない

### no-mistakes の稼働実績

`no-mistakes stats` より: 通した変更 24件 / 11リポジトリ、うち17件で間違いを捕捉して修正（救済率 71%）。
指摘143件、修正71%。段別内訳はレビュー91件・ドキュメント10件。lint/テスト/CI/リベースからの修正はゼロ。
上位は agent-harness(8救済/56修正)、firstmate(8/43)、fm-pilot(1/2)。

`no-mistakes` に接続済みのリポジトリは9本。各 git config に
`~/.no-mistakes/repos/<hash>.git` という macOS 絶対パスが埋まっている。機械が変わると全て切れる。

### firstmate の稼働実績

タスク成果物ディレクトリの作成日: 7/23=4, 7/25=34, 7/26=59(主11+supervision22+consul26), 7/27=12。
リポジトリ別の作業件数（backlog + 完了記録、計93件）:
agent-harness 40 / firstmate 22 / lab_akatsuki_pipeline 19 / MSprimary 5 / fm-pilot 3 / TDF 2 / requirements-agent 1 / agent-swarm 1。
道具自身の整備が7割。ただし導入は 7/23 で、5日目の数字。

本人談: firstmate 以外でも相当回している。上の数字は firstmate 経由分のみ。

## 2. 確認済みの事実（一次情報）

### Claude Code の遠隔操作（決定的）

出典: code.claude.com/docs/en/remote-control, /authentication

- `claude remote-control` / `--remote-control` / `/remote-control` が実在。research preview、Pro/Max/Team/Enterprise
- 実行は自分のマシン。ホストからの outbound HTTPS のみ、着信ポートを開かない
- iOS / Android の Claude アプリから同一セッションを操作できる
- プッシュ通知あり。`/config` の「Push when Claude decides」「Push when actions required」
- サーバーモードで1プロセス同時32セッション（`--capacity` 既定32）
- 制約: ネットワークが約10分切れるとセッション終了
- 制約: `setup-token` / `CLAUDE_CODE_OAUTH_TOKEN` では遠隔操作を張れない。フルスコープの `/login` が必要
- 接続中はセッションのトランスクリプトが Anthropic のサーバーに保存される
- 別機能 Channels: Telegram / Discord / iMessage への公式ブリッジ。許可プロンプトの中継が仕様にある。iMessage は macOS 限定

### Herdr（決定的）

出典: herdr.dev, github.com/ogulcancelik/herdr

- サーバー常駐＋クライアント接続型の多重化ツール。ターミナルエミュレータではない
- 公式の売り文句: "Run all your coding agents from one terminal, on any box, even over ssh.
  Each runs in its own real terminal, on a server that keeps it alive when you close the laptop."
- Linux x86_64 の公式バイナリあり (`herdr-linux-x86_64`)。`curl -fsSL https://herdr.dev/install.sh | sh`
- 遠隔運用は2通り: サーバーに SSH して `herdr`、または手元から `herdr --remote <host>`
- 回線切断でサーバー側ペインは生存。クライアントだけが落ちる
- ライセンスは Apache-2.0。firstmate の資料にある「AGPL/商用デュアル」は古い記述
- Windows 版はプレビュー限定。`--remote` の接続先にはできない
- エージェント状態の判定: claude / grok は画面下部のスナップショットを TOML 規則と突き合わせるヒューリスティック（フックではない）。
  確信が持てないと idle に倒す。つまり「待ちなのに気づかない」が起こりうる
- 公開4か月、0.x、星21,341、未解決課題113件。数週間の連続稼働保証は公式にない
- 版上げ時にサーバー停止が必要な場合があり、停止でペインが死ぬ。`herdr update --handoff` は実験的
- 公式のプッシュ通知や外部イベントAPIは無い。ローカル Unix ソケットの `events.subscribe` のみ
- コミュニティプラグイン AltanS/collie: 「A phone PWA for your herd over Tailscale, with push when an agent needs you」

### Windows 11 Home の限界

出典: Microsoft Learn, github.com/microsoft/WSL

- Hyper-V Manager は Pro 以上。Home には無い（WSL2 用の Virtual Machine Platform は使える）
- WSL2 の `vmIdleTimeout` 既定 60000ms は「誰も使っていない」時の話。常駐プロセスがあれば落ちない
- WSL2 の致命的な壁: session 0 から使えない。Microsoft 社員の課題 #9231 に
  "If wsl.exe is called from session 0, it will exit and display: Access is denied."
  タスクスケジューラの「ログオンしていなくても実行」は session 0 に入るため塞がる
- 回避策は自動ログオン＋ログオン時タスクのみ。自動ログオンは Microsoft 自身が
  "the password is stored in the registry in plain text" と警告
- Home には Windows Update の再起動を制御するグループポリシーが無い。一時停止は最大35日
- 自動ログオン自体は Home でも可能（レジストリ / Sysinternals Autologon）

### Windows で常時稼働 Linux を回す手段の順位（数週間の不在前提）

1. Windows を消して Linux を入れる
2. Pro にして Hyper-V（`AutomaticStartAction = Start`）
3. VirtualBox + VBoxAutostart（Oracle 公式マニュアル ch.9 に Windows サービスとしての手順あり）
4. WSL2（上記の理由で不可）

VMware Workstation は 2024-11-11 から個人・商用とも無料。

### Linux への導入可否

- Claude Code: `curl -fsSL https://claude.ai/install.sh | bash`。SSH 越しのログインは URL をコピーして
  手元のブラウザで開き、出たコードを貼る形。資格情報は `~/.claude/.credentials.json`
- Grok: `curl -fsSL https://x.ai/cli/install.sh | bash`。`grok login --device-auth` で装置コード方式
- treehouse: `herdr` 同様に Linux バイナリあり
- no-mistakes: Linux バイナリあり。デーモンは systemd のユーザーサービス。
  `loginctl enable-linger $USER` を打たないとログアウトで死ぬ
- axi 群（gh-axi, lavish-axi, quota-axi, tasks-axi, chrome-devtools-axi）は全て npm。OS 依存なし
- quota-axi は Linux では macOS キーチェーンを見ず `~/.claude/.credentials.json` を読む。
  現在の `auth_required` 状態は移行で解消する見込み
- chrome-devtools-axi は Google Chrome の実体が必要。ヘッドレス可、X11 不要
- lavish-axi は既定で 127.0.0.1:4387。`ssh -L 4387:127.0.0.1:4387` で手元から見る
- Eternal Terminal は Ubuntu 標準になく PPA が必要。mosh は標準にある

### ホスト候補の実費

| 候補 | 初期 | 月額 | メモリ |
|---|---|---|---|
| 今の Windows 機 + Pro | 13,824円前後（未確認、フル版は28,380円・確認済み） | 電気代 1,200〜1,900円 | 32GB |
| Ryzen 小型機 32GB 新品 | 86,000〜130,000円 | 電気代 540〜860円 | 32GB |
| Mac mini M4 | 16GB 134,800円 / 24GB 206,800円 | 電気代 90円前後 | 16 or 24GB |
| ConoHa VPS 8コア24GB | 0 | 8,577円（まとめトク・税込、更新9,746円） | 24GB |
| さくらVPS 東京 16GB | 0 | 15,400円 | 16GB |
| さくらVPS 東京 32GB | 0 | 30,800円 | 32GB |
| AWS EC2 東京 m7i.2xlarge | 0 | 約$380 + ディスク + 転送 | 32GB |

Hetzner: 東京リージョンなし。CX43(8vCPU/16GB) €15.99 + IPv4 €0.50。
東京からの往復遅延は Frankfurt 239ms / Nuremberg 258ms / Falkenstein 260ms / Helsinki 269ms。
シンガポールは 66ms。

Oracle Cloud Always Free: 2 OCPU / 12GB が上限。さらに公式ドキュメントに
"Idle Always Free compute instances may be reclaimed by Oracle. ... during a 7-day period ...
CPU utilization for the 95th percentile is less than 20%" とあり、静かな週にホストごと回収される。
5本並走には容量も足りない。候補から除外。

### RX 7800 XT の消費電力

出典: ComputerBase (2023-09), Tom's Hardware (2023-12)

- アイドル時のボード消費 12W (4K/60Hz), 15W (4K/144Hz)
- RDNA3 の高アイドル問題は Adrenalin 23.12.1 で解決済み（Navi 32: 28〜33W → 12〜13W）
- デュアル 4K 60+60Hz で 15W、60+144Hz の不一致で 33W
- ゲーム時 249〜250W（AMD 公称 TBP 263W）
- システム全体の壁での消費は 55〜85W が現実的。月1,200〜1,900円、年14,000〜22,000円
- 支配的なのは GPU ではなくプラットフォーム全体と電源ユニットの低負荷効率
- 悪化条件: モニタのリフレッシュレート不一致、FreeSync 無効、Radeon のオーバーレイ

### スマホ側の選択肢

- Moshi (getmoshi.app): iOS + Android。作者は Joel (@odd_joel)。無料枠でフル SSH ターミナル＋通知の無料枠。
  Pro は $7.99/月 または $69.99/年。mosh と Eternal Terminal 対応。tmux / Zellij / Herdr のウィンドウ切替。
  セッション本体は自分のホストへ直接。通知の要約のみ同社サーバー経由（承認質問256文字、プロンプト200、応答80まで）
- SSHHIP (apps.apple.com/us/app/sshhip/id6785186457): 作者は Kun Chen 本人。iOS/iPadOS/visionOS のみ、Android 無し。
  無料 + 1か月全機能試用、その後 $29.99 買い切り。tmux と herdr にワンタップ接続、CommandDial、端末内音声認識、
  画像を SFTP でホストへ。中継サーバーもアカウントも持たない。
  ただし判断待ちのプッシュ通知が無く、App Store 版では mosh が無効化されている（1.13.2）。
  2026-07-03 公開、レビュー0件、3週間で 1.0 → 1.13
- Claude アプリ（iOS/Android）: Remote Control のプッシュ。追加費用なし
- AltanS/collie: Tailscale 越しの PWA。Herdr 用。Android で動き第三者を通らない。未検証

### 日本の家庭回線

- IPoE の MAP-E / DS-Lite が主流。任意ポートへの着信は基本的に取れない
- Tailscale は外向き通信のみで成立し、直接経路が無ければ東京の DERP 中継を使う。着信ポート不要

### kun (kunchenguid) の設計思想

一次情報: firstmate README / docs/architecture.md, 本人の X, axi README

- 希少資源はモデルの呼び出しと自分の注意力。本人の言葉:
  "i find the bottleneck often being my token quota and my attention, not the agents' ability to juggle"
- だから bash で判断できることに1トークンも使わない監視を書く（"zero-token bash watcher"）
- firstmate は "not a model, not a harness, not a skill, not an MCP server, and not a CLI"。
  "There is no app to install: the cloned repo is the distro"
- 理由: "closest analogy is a linux distro ... completely self-aware and self-evolvable.
  it can answer any question about its own behavior, and it can change every bit of itself"
- axi の主張は「トークン予算を第一級の制約として扱う」。gh-axi は GitHub MCP に対し
  成功率 87%→100%、コスト $0.148→$0.050、ターン 6→3。素の gh に対しては 86%→100%、$0.054→$0.050
- 本人の日常環境は常時稼働の Mac mini + Tailscale + SSH:
  "i have a mac at home, and my phone, laptop etc all ssh to it - things are always running and accessible everywhere"
- スマホからの操作は自作 iOS アプリ SSHHIP。X モードは公開メンション用の薄い層であって主経路ではない
- 全リポジトリに共通する形: 自分の傷を道具にする（タブのお手玉→firstmate、マージの雑さ→no-mistakes、
  MCP のスキーマ肥大→axi、夜間実行→gnhf、worktree のコスト→treehouse、OSS の決裁待ち→wheelhouse）
- 調査の結論: firstmate が前提にしているのは「常時稼働の個人用 Unix マシンを1台持つソロの船長」

## 3. 却下したものと理由

- agent-swarm: 会社のチケットをリード役が分解して Docker のワーカーに配る基盤。
  ノートPCの蓋問題とは直交。採用は firstmate の supervision を捨てる決断になる
- cindy: 公開5日目。クライアントのみオープンで制御の要はクラウド側。
  モバイルは「サインイン済みデスクトップを操作する」形なので、そのデスクトップが寝ると終わり
- Oracle Cloud Always Free: 容量不足＋アイドル回収
- Hetzner EU: 東京から 240〜270ms
- AWS EC2: 同じ仕事に対して日本の VPS の3〜4倍
- WSL2: session 0 の壁と自動ログオンの平文パスワード
- デュアルブート: 片方しか動かない。ゲームのたびに艦隊が止まり、不在中の再起動でどちらが起きるか不定

## 4. 未解決の問い

- ホストをどれにするか（今の Windows 機 + Pro / 小型機 / Mac mini / VPS）
- no-mistakes のレビュー役が claude か codex しか選べない。captain.md は Claude 週次上限を守れとしている。
  `acp:<target>` 経由で grok を挿せるかは未確認
- Herdr の数週間連続稼働の実績が不明。版上げ時のペイン喪失をどう扱うか
- 未コミットの変更は remote では守れない。ホストが死んだとき編集中のものは取り出せない
- 個人データ線をどこに置くか。家一軒が失われた場合の複製

## 5. 記録の欠陥（別途対応が必要）

- `agent-harness/_dev/plan/second-machine-transport.md` と
  `agent-harness/_dev/archive/decisions/2026-07-16-transport-selection.md` が同じ日付で矛盾する。
  決定記録は "The desktop is a third machine, not the Windows second PC"、
  計画は "マシン構成(owner 確定 2026-07-16): 常時稼働 desktop = Windows(server 役)"。
  訂正の追記なく両方が現役
- owner は 2026-07-28 時点でこの計画を認識していないと述べた。「owner 確定」の記述の裏付けが必要
- `bin/fm-turnend-guard.sh` はセッションロックの保持状態を見ないため、読み取り専用セッションに対して
  規則が禁じている監視の立て直しを要求し続ける
- firstmate の Herdr 資料がライセンスを AGPL/商用デュアルと記述しているが実際は Apache-2.0
