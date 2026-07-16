#!/bin/sh
# ivy-cursor の install / uninstall ── ~/.cursor/extensions にこの拡張フォルダへの symlink を張るだけ。
# build 無し・npm 依存ゼロなので、symlink 1本で dogfooding できる(編集は即反映・reload で効く)。
# 冪等: 同じ symlink があれば何もしない。owner のプロファイル以外には触らない。
#
# 使い方:
#   sh install.sh              # インストール(symlink を張る)
#   sh install.sh uninstall    # アンインストール(symlink を消す)
set -eu

EXT_DIR=$(cd "$(dirname "$0")" && pwd)          # このスクリプトの居るフォルダ = 拡張本体
LINK="$HOME/.cursor/extensions/ivy.ivy-cursor"  # Cursor が拡張を読む場所

# 受け付けるのは install(引数なし含む)と uninstall だけ。未知の引数(--help 等)は
# install の既定に倒さず usage を出して即中止 ── 何も変更しない(誤って symlink を張らない)。
ACTION=${1:-install}
if [ "$ACTION" != "install" ] && [ "$ACTION" != "uninstall" ]; then
  echo "usage: sh install.sh [install|uninstall]" >&2
  exit 1
fi

if [ "$ACTION" = "uninstall" ]; then
  if [ -L "$LINK" ]; then
    rm "$LINK"
    echo "uninstall: symlink を削除した ── $LINK"
  else
    echo "uninstall: symlink は無い(既に未インストール)── $LINK"
  fi
  echo "Cursor を再起動(または Developer: Reload Window)で反映。"
  exit 0
fi

mkdir -p "$HOME/.cursor/extensions"

# 冪等: 既に同じ先を指す symlink なら何もしない
if [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$EXT_DIR" ]; then
  echo "install: 既にインストール済み(symlink は $EXT_DIR を指す)"
else
  # 既存の別 symlink / 残骸があれば張り替える(実ディレクトリなら安全のため触らず中止)
  if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
    echo "中止: $LINK が symlink でない実体 ── 手で確認してから再実行してください" >&2
    exit 1
  fi
  [ -L "$LINK" ] && rm "$LINK"
  ln -s "$EXT_DIR" "$LINK"
  echo "install: symlink を張った ── $LINK -> $EXT_DIR"
fi
echo "Cursor を再起動(または Developer: Reload Window)で反映。activity bar の Ivy アイコンから view 一覧が開く。"
