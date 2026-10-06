# transplant decisions(追記のみ)

## 2026-07-11 skill 起こし -- 設計判断

- なぜ tarball 転送か: `~/dotfiles` と `~/Projects/tabby-claude-status` は remote 無しのローカル repo。private なローカル repo に GitHub remote を強制せず、1つの可搬 tarball で運ぶのが最小摩擦。オフラインでも効く・両 OS で同じ入口。
- なぜ `~/.claude` は同梱せず clone か: 既に remote(`claude-skills.git`)有り。数百 MB を bundle に入れる意味が無く、clone URL を manifest に書くだけで足りる。捕捉範囲(owner 選択)にも ~/.claude 一式は含まれていない。
- なぜ bootstrap を再実装しないか: `~/dotfiles/bootstrap.sh` が既に brew 導入 -> brew bundle -> starship symlink -> tools.zsh wire を冪等にやる。restore_mac はそこへ委譲し、Tabby と secret チェックリストだけ足す。重複実装は乖離の温床。
- secret は二層で担保: (1) capture 側で `.zshrc` の API key を redact して template 化・gh token/history/鍵は最初から入れない。(2) 最後に secret_scan.sh を bundle へ当て、既知パターンが出たら tarball を破棄。文言だけでなく機械ゲートで止める。値は表示せずファイル名とパターン名だけ出す。
- Windows は部分移植と割り切る: brew/zsh は Windows に無い。写せるもの(Tabby 設定/プラグイン・~/.claude・starship・cross-platform CLI)を入れ、Mac 専用(macmon/swiftbar/端末玩具)と zsh 一式は skip として正直に列挙する。「全部移せた」と見せない。写像表は reference/windows.md に一次記述。
- 検証境界: 移植先 PC がこの環境に無いので、restore は `--dry-run` / `-DryRun` までを検証境界とする。capture と secret_scan は実走で検証(negative test = 細工 bundle でゲートが非0 exit することを確認)。

## 2026-07-17 tabby プラグイン source を capture 対象から外す

- 変更: transplant は自作 Tabby プラグインの source(旧 `~/Projects/tabby-claude-status`)を bundle へ焼くのをやめた。capture.sh の tar 取り込みを撤去し、restore_mac / restore_win の source 復元・`file:` dep 書き換え・`npm install` も撤去した。Tabby の `config.yaml` と `plugins/package.json`(プラグイン台帳)の capture/restore は維持する。
- なぜ: owner 自作の Tabby プラグイン(グロー本体 + tabby-ime-fix)を agent-harness 内 `packages/tabby-claude-status/` へ取り込んだ。agent-harness 自体は別 PC へ git clone で運ばれる(README「For another PC, clone this repository」)ので、プラグイン source は今後 agent-harness の clone に同梱されて運ばれる。transplant が別途 source を tarball へ capture する必要がなくなり、二重運搬になる。
- transplant の残る役割: Tabby 本体の設定(`config.yaml` と `plugins/package.json`)の capture/restore に専念する。プラグインのビルドと Tabby plugins dir への配置(`file:` dep 解決、Windows での絶対パス書き換え)は agent-harness README「Tabby plugins」節と reference/windows.md の手動手順へ委譲し、transplant では重複実装しない(harness は node/npm を運ばない方針)。
- 旧独立 repo `~/Projects/tabby-claude-status` は履歴凍結先として残す(削除も編集もしない)。live source ではなくなった。
