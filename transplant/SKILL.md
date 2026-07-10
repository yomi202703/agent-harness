---
name: transplant
description: 今の Mac の setup 環境を別 PC へ丸ごと移す -- Homebrew(Brewfile)・Tabby 設定と自作プラグイン・シェル/ドットファイルを1つの可搬 tarball に捕捉し、新 Mac または Windows で復元する。secret(API key・GitHub token・SSH 鍵)は絶対に bundle へ入れず、redact + 走査ゲートで担保し復元側で手動 re-auth させる。既存 ~/dotfiles/bootstrap.sh と ~/.claude の git remote を再実装せず編成する。トリガー例「setup を別 PC に移植」「環境ごと移す」「Tabby ごと移植」「新しい Mac/Windows に移行」。
---

# transplant

Mac の setup を別 PC へ移す skill。決定的な梱包/復元は scripts、判断(何が secret か・Windows で何を skip するか)は reference の台帳と LLM。ゼロから inventory を作らず、既にある背骨を編成する:

- `~/dotfiles`(Brewfile + bootstrap.sh + shell + starship): 復元の背骨。bootstrap は secret を触らない。
- `~/.claude`(git remote 有り): agent brain。bundle に入れず clone。
- `~/Projects/tabby-claude-status`(remote 無しのローカル repo): 自作 Tabby プラグインの実体。生ファイルで運ぶ。

## 3モード

### capture(旧 Mac で走らせる)

`sh scripts/capture.sh [出力ルート]`(既定 `~/transplant-bundle`)。焼くもの:

- Brewfile を再 dump(手 dump と差分が出たら警告)。
- dotfiles 一式(`.git` 除く)。
- Tabby: `config.yaml` 1枚 + `plugins/package.json` + 自作 project の生ソース(`.git`/`node_modules`/`dist`/`.ivy` 除く)。
- `zshrc.template`: `.zshrc` の `WORKER_LLM_API_KEY` の値だけ伏せ字にしたもの。生 `.zshrc` は入れない。
- `manifest.md`: 同梱物・OS 別復元手順・secret チェックリスト・`~/.claude` の clone URL。

最後に `secret_scan.sh` を bundle へ当て、既知パターン(reference/scope.md)が1件でも出たら tarball を破棄して止まる。これが「secret を bundle に入れない」の機械的担保。捕捉/除外を変えたら scope.md と capture.sh を同 commit で追従する。

### restore-mac(新 Mac で走らせる)

`sh scripts/restore_mac.sh <tarball> [--dry-run]`。既存 `~/dotfiles/bootstrap.sh` へ委譲する(brew 導入 -> `brew bundle` -> starship symlink -> tools.zsh wire を再実装しない)。加えて `~/.claude` を clone、Tabby 設定を配置(既存は backup)、自作 project を `~/Projects` へ戻して `npm install` で file: dep をリンク、最後に secret チェックリストを表示。`--dry-run` は実変更せず手順を列挙する(移植先が無い時の検証境界)。

### restore-win(新 Windows で走らせる)

`pwsh -File scripts/restore_win.ps1 -Bundle <tarball か展開 dir> [-DryRun]`。Windows は部分移植。Tabby 設定(`%AppData%\tabby`)・自作プラグイン(file: dep を絶対パスへ書き換えて npm install)・`~/.claude` clone・starship(PowerShell profile へ)を入れ、winget/scoop 行を生成表示する。zsh 一式や Mac 専用(macmon/swiftbar 等)は skip として正直に列挙する。写像表の一次記述は reference/windows.md。

## secret 方針

bundle には secret を入れない。除外して復元側で手動 re-auth させるもの: `.zshrc` の `WORKER_LLM_API_KEY`(template のみ運ぶ)、`~/.config/gh` の OAuth token(`gh auth login` し直す)、`~/.zsh_history`、`~/.ssh` の秘密鍵。一次記述と走査パターンは reference/scope.md。新しい secret 源を捕捉範囲へ足すたび scope.md とパターンに1行足す。

## 完了レポートの形

restore は最後に3区分で返す: 適用したもの / skip したもの(Windows の Mac 専用や zsh 一式)/ 手動残(secret チェックリスト)。capture は bundle パス・tarball パス・同梱物一覧を返す。
