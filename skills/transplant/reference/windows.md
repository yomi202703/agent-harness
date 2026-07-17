# Mac から Windows への写像表

Windows 移植は本質的に部分移植。restore_win.ps1 はこの表に従い、写せるものを入れ、写せないものを skip として正直に列挙する。パッケージ ID を直したらここが一次記述。ただし自作 Tabby プラグインのビルドと配置は script では行わず、agent-harness README「Tabby plugins」節の手動手順へ委譲する(restore_win は Tabby 設定 = config.yaml + plugins/package.json の配置まで)。

## 前提ツール(先に入れる)

- winget: Windows 10/11 標準(App Installer)。
- scoop: `iwr -useb get.scoop.sh | iex`(winget に無い CLI の受け皿)。
- Node.js: winget `OpenJS.NodeJS`(npm globals と Tabby プラグイン build に要る)。
- uv: winget `astral-sh.uv`(Python ツール管理・Mac と同じ `uv tool install`)。

## Homebrew formula の写像

| brew | Windows | 手段 |
|---|---|---|
| ast-grep | `ast-grep` | scoop |
| curl | 標準搭載(Win10+) / `cURL.cURL` | winget |
| ffmpeg | `Gyan.FFmpeg` / `ffmpeg` | winget / scoop |
| glow | `charmbracelet.glow` / `glow` | winget / scoop |
| go | `GoLang.Go` / `go` | winget / scoop |
| marp-cli | `@marp-team/marp-cli` | npm(可搬) |
| pandoc | `JohnMacFarlane.Pandoc` / `pandoc` | winget / scoop |
| pipx | `pipx` / `pip install pipx` | scoop / pip |
| poppler | `poppler` | scoop |
| starship | `Starship.Starship` / `starship` | winget / scoop |

## Homebrew formula で skip(Windows で意味を成さない)

- cbonsai / nyancat / pipes-sh / tty-clock: unix ターミナル玩具。
- libcaca: 依存ライブラリ(単体不要)。
- macmon: Apple Silicon 専用モニタ。
- timg / tmux / ttyd: unix 端末前提(tmux/ttyd は WSL でのみ)。
- zsh-autosuggestions / zsh-syntax-highlighting: zsh は Windows 標準に無い。

## Homebrew cask の写像

| cask | Windows | 手段 |
|---|---|---|
| tabby | `Eugeny.Tabby` | winget(最重要) |
| chromium | `Hibbiki.Chromium` | winget |
| codex | `@openai/codex` | npm(可搬) |
| quarto | `Posit.Quarto` | winget |
| r-app | `RProject.R` | winget |
| rstudio | `Posit.RStudio` | winget |
| wezterm | `wez.wezterm` / `wezterm` | winget / scoop |
| swiftbar | skip | Mac メニューバー専用 |

## uv ツール / npm globals(そのまま可搬)

- uv: `uv tool install ruff deadcode vulture pyright`、`uv tool install pytest --with coverage --with hypothesis --with openpyxl --with pytest-regressions`。Brewfile の `uv "-"` は捕捉痕なので無視。
- npm: `npm i -g @google/gemini-cli docx gh-axi knip pptxgenjs tasks-axi ts-prune`。

## パスと shell の差

- Tabby 設定: Mac `~/Library/Application Support/tabby/` -> Windows `%AppData%\tabby\`(= `$env:APPDATA\tabby`)。
- Tabby プラグインの `file:` dep: Mac は相対パスがそのまま解決するが、Windows は配置が変わるので復元先の絶対パスへ書き換えてから `npm install`。この書き換え・配置・ビルドは restore_win.ps1 では行わず、agent-harness README「Tabby plugins」節の手動手順で行う(restore_win は config.yaml と plugins/package.json の配置までを担う)。プラグイン source は agent-harness の `packages/tabby-claude-status/` に同梱され clone で運ばれる。
- shell: `.zshrc` / `shell/tools.zsh` / `shell/ai-cmd.zsh` は zsh 前提で N/A。starship だけ PowerShell profile(`$PROFILE`)へ `Invoke-Expression (&starship init powershell)` を追記して拾う。starship.toml は `~/.config/starship.toml`(Windows でも `$HOME\.config\starship.toml`)。
- `~/.claude`: git clone がそのまま効く(Claude Code は Windows でも動く)。
- secret: Mac と同じ -- `gh auth login` 再実行、`WORKER_LLM_*` は PowerShell profile か環境変数へ手入力。
