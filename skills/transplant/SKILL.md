---
name: transplant
description: 今の Mac の setup 環境を別 PC へ丸ごと移す -- Homebrew(Brewfile)・Tabby 設定・シェル/ドットファイルを1つの可搬 tarball に捕捉し、新 Mac または Windows で復元する。自作 Tabby プラグインの source は agent-harness に同梱され clone で運ばれるため tarball には焼かない。secret(API key・GitHub token・SSH 鍵)は絶対に bundle へ入れず、redact + 走査ゲートで担保し復元側で手動 re-auth させる。既存 ~/dotfiles/bootstrap.sh と ~/.claude の git remote を再実装せず編成する。トリガー例「setup を別 PC に移植」「環境ごと移す」「Tabby ごと移植」「新しい Mac/Windows に移行」。
---

# transplant

Mac の setup を別 PC へ移す skill。決定的な梱包/復元は scripts、判断(何が secret か・Windows で何を skip するか)は reference の台帳と LLM。ゼロから inventory を作らず、既にある背骨を編成する:

- `~/dotfiles`(Brewfile + bootstrap.sh + shell + starship): 復元の背骨。bootstrap は secret を触らない。
- `~/.claude`(git remote 有り): agent brain。bundle に入れず clone。
- `packages/tabby-claude-status/`(agent-harness 同梱): 自作 Tabby プラグインの source。agent-harness の clone で運ばれるので bundle には入れない。ビルド/配置手順の一次記述は agent-harness README「Tabby plugins」節。

## 3モード

### capture(旧 Mac で走らせる)

`sh scripts/capture.sh [出力ルート]`(既定 `~/transplant-bundle`)。焼くもの:

- Brewfile を再 dump(手 dump と差分が出たら警告)。
- dotfiles 一式(`.git` 除く)。
- Tabby: `config.yaml` 1枚 + `plugins/package.json`(自作プラグインの台帳)。プラグイン source は agent-harness 同梱なので焼かない。
- `zshrc.template`: `.zshrc` の `WORKER_LLM_API_KEY` の値だけ伏せ字にしたもの。生 `.zshrc` は入れない。
- `manifest.md`: 同梱物・OS 別復元手順・secret チェックリスト・`~/.claude` の clone URL。

最後に `secret_scan.sh` を bundle へ当て、既知パターン(reference/scope.md)が1件でも出たら tarball を破棄して止まる。これが「secret を bundle に入れない」の機械的担保。

### restore-mac(新 Mac で走らせる)

`sh scripts/restore_mac.sh <tarball> [--dry-run]`。既存 `~/dotfiles/bootstrap.sh` へ委譲する(brew 導入 -> `brew bundle` -> starship symlink -> tools.zsh wire を再実装しない)。加えて `~/.claude` を clone、Tabby 設定(config.yaml + plugins/package.json)を配置(既存は backup)、最後に secret チェックリストを表示。プラグインのビルド/配置は agent-harness README「Tabby plugins」節の手動手順へ委譲する(harness は node/npm を運ばない)。`--dry-run` は実変更せず手順を列挙する(移植先が無い時の検証境界)。

### restore-win(新 Windows で走らせる)

`pwsh -File scripts/restore_win.ps1 -Bundle <tarball か展開 dir> [-DryRun]`。Windows は部分移植。Tabby 設定(`%AppData%\tabby` に config.yaml + plugins/package.json)・`~/.claude` clone・starship(PowerShell profile へ)を入れ、winget/scoop 行を生成表示する。プラグインのビルドと Windows での file: dep 書き換え/配置は agent-harness README と reference/windows.md の手動手順へ委譲する。zsh 一式や Mac 専用(macmon/swiftbar 等)は skip として正直に列挙する。写像表の一次記述は reference/windows.md。

## secret 方針

bundle には secret を入れない。除外して復元側で手動 re-auth させるもの: `.zshrc` の `WORKER_LLM_API_KEY`(template のみ運ぶ)、`~/.config/gh` の OAuth token(`gh auth login` し直す)、`~/.zsh_history`、`~/.ssh` の秘密鍵。一次記述と走査パターンは reference/scope.md。

## 完了レポートの形

restore は最後に3区分で返す: 適用したもの / skip したもの(Windows の Mac 専用や zsh 一式)/ 手動残(secret チェックリスト)。capture は bundle パス・tarball パス・同梱物一覧を返す。
