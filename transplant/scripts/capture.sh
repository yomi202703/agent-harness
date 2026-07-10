#!/bin/sh
# capture.sh - 旧 Mac で走らせて setup 環境を1つの可搬 tarball に焼く。
# 冪等(再走で bundle を作り直す)。secret は入れない -- 最後に secret_scan で担保。
# 捕捉/除外の一次記述は reference/scope.md。
# 使い方: sh capture.sh [出力ルート]   (既定 ~/transplant-bundle)
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT_ROOT="${1:-$HOME/transplant-bundle}"
B="$OUT_ROOT/bundle"
DOTFILES="$HOME/dotfiles"
TABBY_APP="$HOME/Library/Application Support/tabby"
TABBY_PROJECT="$HOME/Projects/tabby-claude-status"
STAMP="$(date +%Y%m%d)"
TARBALL="$OUT_ROOT/transplant-$STAMP.tar.gz"

echo "transplant capture -> $B"
rm -rf "$B"
mkdir -p "$B/dotfiles" "$B/tabby"

# 1. Brewfile 再 dump(stdout -> ファイル)。手 dump と差分が出たら警告。
if command -v brew >/dev/null 2>&1; then
  brew bundle dump --file=- >"$B/Brewfile" 2>/dev/null || true
  if [ -f "$DOTFILES/Brewfile" ] && ! diff -q "$DOTFILES/Brewfile" "$B/Brewfile" >/dev/null 2>&1; then
    echo "  warn: ~/dotfiles/Brewfile が最新 dump と差分あり(手 dump が古いかも)"
  fi
else
  echo "  warn: brew 無し -- Brewfile を dump できない"
fi

# 2. dotfiles 一式(.git を除く実体)。
if [ -d "$DOTFILES" ]; then
  for f in Brewfile bootstrap.sh starship.toml README.md; do
    [ -e "$DOTFILES/$f" ] && cp "$DOTFILES/$f" "$B/dotfiles/"
  done
  [ -d "$DOTFILES/shell" ] && cp -R "$DOTFILES/shell" "$B/dotfiles/shell"
  # dump した Brewfile を正とする(手 dump より新しい)。
  [ -f "$B/Brewfile" ] && cp "$B/Brewfile" "$B/dotfiles/Brewfile"
else
  echo "  warn: ~/dotfiles 無し -- 背骨を捕捉できない"
fi

# 3. Tabby(実 config 1枚 + プラグイン台帳 + 自作 project の生ファイル)。
if [ -f "$TABBY_APP/config.yaml" ]; then
  cp "$TABBY_APP/config.yaml" "$B/tabby/config.yaml"
fi
if [ -f "$TABBY_APP/plugins/package.json" ]; then
  mkdir -p "$B/tabby/plugins"
  cp "$TABBY_APP/plugins/package.json" "$B/tabby/plugins/package.json"
fi
if [ -d "$TABBY_PROJECT" ]; then
  # .git / node_modules / dist / .ivy を除いて生ファイルを運ぶ。
  ( cd "$(dirname "$TABBY_PROJECT")" && \
    tar --exclude='.git' --exclude='node_modules' --exclude='dist' --exclude='.ivy' \
        -cf - "$(basename "$TABBY_PROJECT")" ) | ( cd "$B/tabby" && tar -xf - )
fi

# 4. .zshrc を redact -> zshrc.template(API key の値だけ潰す)。生 .zshrc は入れない。
if [ -f "$HOME/.zshrc" ]; then
  sed -E 's/^(export WORKER_LLM_API_KEY=").*(")/\1<REDACTED-SET-ON-TARGET>\2/' \
    "$HOME/.zshrc" >"$B/zshrc.template"
fi

# 5. manifest.md(インベントリ要約 + 復元手順 + secret チェックリスト)。
cat >"$B/manifest.md" <<'MANIFEST'
# transplant bundle manifest

この bundle は旧 Mac の setup 環境の可搬スナップショット。secret は入っていない
(redact 済み zshrc.template のみ)。復元は移植先 OS に応じて下記。

## 同梱物

- dotfiles/ : Brewfile・bootstrap.sh・shell/(tools.zsh, ai-cmd.zsh)・starship.toml・README.md
- tabby/config.yaml : Tabby 設定
- tabby/plugins/package.json : 自作プラグイン台帳
- tabby/tabby-claude-status/ : 自作 Tabby プラグインの生ソース
- zshrc.template : .zshrc の redact 版(WORKER_LLM_API_KEY は伏せ字)

## 別 repo(bundle に含めず clone する)

- ~/.claude : git clone https://github.com/yomi202703/claude-skills.git ~/.claude

## 復元

- 新 Mac  : sh <skill>/scripts/restore_mac.sh <この tarball>
- 新 Win  : pwsh -File <skill>\scripts\restore_win.ps1 -Bundle <展開先>
  (Windows は部分移植 -- 写せない Mac 専用は skip として列挙される)

## secret チェックリスト(手動 re-auth -- bundle には無い)

- [ ] WORKER_LLM_API_KEY を新機の .zshrc(または PowerShell profile)へ手入力
- [ ] gh auth login(GitHub CLI OAuth を再取得。旧機の token は運ばない)
- [ ] SSH 鍵が要るなら password manager 等の安全経路で持ち込む(bundle には無い)
MANIFEST

# 6. tarball 梱包。
( cd "$OUT_ROOT" && tar -czf "$TARBALL" -C "$OUT_ROOT" bundle )

# 7. secret ゲート -- hit したら tarball も bundle も消して止まる。
if ! sh "$HERE/secret_scan.sh" "$B"; then
  echo "capture: secret 検出 -- bundle と tarball を破棄した。捕捉範囲を見直せ。" >&2
  rm -f "$TARBALL"
  rm -rf "$B"
  exit 1
fi

echo ""
echo "capture 完了:"
echo "  bundle : $B"
echo "  tarball: $TARBALL"
echo "  同梱   :"
( cd "$B" && find . -maxdepth 2 -type f | sed 's/^/    /' )
