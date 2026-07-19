# 捕捉/除外の台帳

capture が何を bundle に入れ、何を入れないか。secret 判定の一次記述。ここを変えたら capture.sh と secret_scan.sh を同 commit で追従する。

## 入れる(可搬・secret-free)

- dotfiles 一式(`~/dotfiles` から `.git` を除いた実体): `Brewfile`・`bootstrap.sh`・`shell/tools.zsh`・`shell/ai-cmd.zsh`・`starship.toml`・`README.md`。復元の背骨。bootstrap.sh は secret を触らない設計。
- Brewfile の再 dump(`brew bundle dump`)。`~/dotfiles/Brewfile` と差分が出たら capture が警告する(手 dump が古い兆候)。
- 常用ターミナル設定: `~/.config/ghostty/config`(cmux が端末描画とキーバインドに使う)と `~/.config/cmux/cmux.json`。どちらも harnessctl の管理外なので可搬性は capture が担う。
- Tabby 設定(退役予定): `~/Library/Application Support/tabby/config.yaml` の実体1枚のみ。
- Tabby プラグイン台帳(退役予定): `~/Library/Application Support/tabby/plugins/package.json`(自作プラグインへの `file:` dep 一覧)。
- redact 済み `zshrc.template`: `~/.zshrc` の `WORKER_LLM_API_KEY` の値だけ `<REDACTED-SET-ON-TARGET>` に潰したもの。BridgeSpace 統合ブロックや PATH 行など secret でない部分は残す。

## 入れない(secret ・復元側で手動 re-auth)

- `~/.zshrc` の生ファイル: `WORKER_LLM_API_KEY`(平文 API key、prefix `bytecompute_`)を含む。template だけ運ぶ。
- `~/.config/gh/hosts.yml` / `config.yml`(GitHub CLI OAuth token・mode 600)。復元側で `gh auth login` し直す。
- `~/.zsh_history`(prompt に打った secret の可能性)。
- `~/.ssh/` の秘密鍵(調査では未検出だが、復元手順で「鍵の持ち込みは password manager 等の安全経路で」と明示させる)。

## 入れない(不要・非可搬)

- 自作 Tabby プラグインの source: agent-harness の `packages/tabby-claude-status/` に同梱され clone で運ばれるので bundle には焼かない。退役予定(agent-harness README「Terminal」節)。
- `~/.claude` 本体: git remote `https://github.com/yomi202703/claude-skills.git` 有り。manifest に clone URL を書くだけで足り、数百 MB を運ばない。
- Tabby の `.bak*` / `.backup` / `.before-*` 設定 backup(古い・冗長)。
- Tabby の Electron runtime state: `Cookies`・`DIPS`・`Session Storage`・`Local Storage`・`GPUCache`・`log.txt`・`SingletonLock`・`Crashpad` 等。
- `node_modules` / `dist` / `.git`(復元側で入れ直す)。

## secret ゲート

capture の最終ステップで secret_scan.sh を bundle 展開物へ当てる。既知パターン(下記)が1件でも hit したら tarball を消して非0 exit で止まる。ここが「secret を絶対 bundle に入れない」の機械的担保。

- `bytecompute_[A-Za-z0-9]{8,}`(WORKER_LLM の API key)
- `gh[pousr]_[A-Za-z0-9]{20,}`(GitHub token)
- `AKIA[0-9A-Z]{16}`(AWS access key)
- `-----BEGIN [A-Z]+ ?PRIVATE KEY-----`(秘密鍵の PEM ヘッダ・dashes 込みで厳格化しソース中の "PRIVATE KEY" 言及を誤検出しない)
- `xox[baprs]-[A-Za-z0-9-]{10,}`(Slack token)

新しい secret 源を捕捉範囲に足すたび、この台帳とパターンに1行足す。
