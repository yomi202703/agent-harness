#!/bin/sh
# Ivy.app を組み立てて ~/Applications に置く(ダブルクリック起動アイコン)。
# source(committed): make_icon.py / launch.sh / Info.plist。
# 生成物(gitignore): Ivy.iconset / Ivy.icns / Ivy.app。
# 冪等 ── 何度流しても同じ。skill は AI 側の操作面として存続し、この .app は人の起動面。
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$HERE"

# 1) アイコン(PIL → iconset → icns)
python3 make_icon.py
iconutil -c icns Ivy.iconset -o Ivy.icns

# 2) .app バンドルを組む
APP="$HERE/Ivy.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp Info.plist "$APP/Contents/Info.plist"
cp Ivy.icns "$APP/Contents/Resources/Ivy.icns"
cp launch.sh "$APP/Contents/MacOS/Ivy"
chmod +x "$APP/Contents/MacOS/Ivy"

# ad-hoc 署名 ── 無署名だと LaunchServices が launch を渋る事がある(-10669)。
codesign --force --deep -s - "$APP" 2>/dev/null || true

# 3) ~/Applications へ設置(user 領域 ── sudo 不要)+ LaunchServices に登録
DEST="$HOME/Applications/Ivy.app"
rm -rf "$DEST"
cp -R "$APP" "$DEST"
LSREG=/System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister
[ -x "$LSREG" ] && "$LSREG" -f "$DEST" || true
touch "$DEST"

echo "installed: $DEST"
echo "起動: Finder で ~/Applications/Ivy をダブルクリック(or open -a Ivy)"
