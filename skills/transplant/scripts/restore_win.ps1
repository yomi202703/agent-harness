# restore_win.ps1 - 新 Windows で bundle から setup を部分再構築する。
# Windows は本質的に部分移植。写せるもの(Tabby 設定/プラグイン, ~/.claude, git,
# starship)を入れ、写せない Mac 専用は skip として正直に列挙する。
# 写像表の一次記述は reference/windows.md。
# 使い方: pwsh -File restore_win.ps1 -Bundle <tarball か展開済み bundle dir> [-DryRun]
param(
    [Parameter(Mandatory = $true)][string]$Bundle,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"

function Run($desc, $action) {
    if ($DryRun) { Write-Host "  [dry-run] $desc" }
    else { Write-Host "  + $desc"; & $action }
}

# bundle が tarball なら展開、dir ならそのまま。
$bundleDir = $Bundle
if ($Bundle -like "*.tar.gz" -or $Bundle -like "*.tgz") {
    $work = Join-Path $env:TEMP ("transplant-" + [System.IO.Path]::GetRandomFileName())
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    tar -xzf $Bundle -C $work
    $bundleDir = Join-Path $work "bundle"
}
if (-not (Test-Path $bundleDir)) { throw "bundle が見つからない: $bundleDir" }

$appData = $env:APPDATA
$tabbyDir = Join-Path $appData "tabby"
$tabbyPlugins = Join-Path $tabbyDir "plugins"
$projDir = Join-Path $env:USERPROFILE "Projects\tabby-claude-status"
$stamp = Get-Date -Format "yyyyMMddHHmmss"

Write-Host "restore_win: bundle = $bundleDir"

# 1. Tabby 設定を %AppData%\tabby へ(既存は backup)。
Run "mkdir $tabbyDir" { New-Item -ItemType Directory -Force -Path $tabbyDir | Out-Null }
$cfgSrc = Join-Path $bundleDir "tabby\config.yaml"
if (Test-Path $cfgSrc) {
    $cfgDst = Join-Path $tabbyDir "config.yaml"
    if (Test-Path $cfgDst) { Run "backup 既存 config" { Copy-Item $cfgDst "$cfgDst.pre-transplant.$stamp" } }
    Run "copy config.yaml" { Copy-Item $cfgSrc $cfgDst -Force }
}

# 2. 自作プラグイン project を復元し、file: dep を絶対パスへ書き換えて npm install。
$projSrc = Join-Path $bundleDir "tabby\tabby-claude-status"
if (Test-Path $projSrc) {
    Run "copy project -> $projDir" { Copy-Item $projSrc $projDir -Recurse -Force }
    $pkgSrc = Join-Path $bundleDir "tabby\plugins\package.json"
    if (Test-Path $pkgSrc) {
        Run "mkdir $tabbyPlugins" { New-Item -ItemType Directory -Force -Path $tabbyPlugins | Out-Null }
        # 相対 file: dep を復元先の絶対パスへ書き換える(Mac と配置が違うため)。
        Run "rewrite file: deps -> 絶対パス" {
            $abs = $projDir.Replace('\', '/')
            (Get-Content $pkgSrc -Raw).
                Replace("file:../../../../Projects/tabby-claude-status", "file:$abs") |
                Set-Content (Join-Path $tabbyPlugins "package.json")
        }
        Run "npm install (plugins)" { Push-Location $tabbyPlugins; npm install; Pop-Location }
    }
}

# 3. ~/.claude を clone(git があれば)。
$claudeDir = Join-Path $env:USERPROFILE ".claude"
if (Test-Path (Join-Path $claudeDir ".git")) { Write-Host "  ~/.claude 既存 -- clone skip" }
else { Run "git clone claude-skills -> ~/.claude" { git clone https://github.com/yomi202703/claude-skills.git $claudeDir } }

# 4. starship を PowerShell profile へ(可搬部分だけ拾う)。
$starshipToml = Join-Path $bundleDir "dotfiles\starship.toml"
if (Test-Path $starshipToml) {
    $cfgHome = Join-Path $env:USERPROFILE ".config"
    Run "place starship.toml -> ~/.config" { New-Item -ItemType Directory -Force -Path $cfgHome | Out-Null; Copy-Item $starshipToml (Join-Path $cfgHome "starship.toml") -Force }
    Run "wire starship init into `$PROFILE" {
        $line = 'Invoke-Expression (&starship init powershell)'
        if (-not (Test-Path $PROFILE)) { New-Item -ItemType File -Force -Path $PROFILE | Out-Null }
        if (-not (Select-String -Path $PROFILE -Pattern 'starship init' -Quiet)) { Add-Content $PROFILE "`n$line" }
    }
}

# 5. winget/scoop 行を生成して表示(自動実行せず -- owner が精査して流す)。
Write-Host ""
Write-Host "restore_win: パッケージは下記を精査して流す(reference/windows.md の写像):"
Write-Host "  winget install Eugeny.Tabby Starship.Starship JohnMacFarlane.Pandoc GoLang.Go OpenJS.NodeJS astral-sh.uv"
Write-Host "  winget install Hibbiki.Chromium Posit.Quarto RProject.R Posit.RStudio wez.wezterm Gyan.FFmpeg"
Write-Host "  scoop install ast-grep glow poppler pipx"
Write-Host "  npm i -g @google/gemini-cli docx gh-axi knip pptxgenjs tasks-axi ts-prune @marp-team/marp-cli @openai/codex"
Write-Host "  uv tool install ruff deadcode vulture pyright; uv tool install pytest --with coverage --with hypothesis --with openpyxl --with pytest-regressions"

# 6. skip と secret を正直に列挙。
Write-Host ""
Write-Host "restore_win: Windows で skip(Mac 専用):"
Write-Host "  macmon, swiftbar, cbonsai, nyancat, pipes-sh, tty-clock, timg, tmux, ttyd, libcaca"
Write-Host "  zsh 一式(.zshrc / tools.zsh / ai-cmd.zsh)-- zsh は Windows 標準に無い。starship のみ拾った。"
Write-Host ""
Write-Host "restore_win: 残りは手動(secret は bundle に無い):"
Write-Host "  1) zshrc.template を参考に WORKER_LLM_* を PowerShell profile か環境変数へ実値で設定"
Write-Host "  2) gh auth login(GitHub CLI OAuth を再取得)"
Write-Host "  3) SSH 鍵が要るなら安全経路で持ち込む"
Write-Host "  4) Tabby を再起動してプラグインの読み込みを確認"
if ($DryRun) { Write-Host "  (dry-run だった -- 実変更はしていない)" }
