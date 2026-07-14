#!/bin/sh
# Ivy.app の起動本体(Contents/MacOS/Ivy として焼かれる)。
# Finder ダブルクリック起動 ── ログインシェルの profile は載らないので絶対パスで書く。
# 役割: (1) ivy server(:8090)が落ちていれば detach 起動 (2) Chrome を app モードで開く。
# server は session/app を跨いで生きる設計(CLAUDE.md)── Chrome を閉じても落とさない(nohup)。
PORT=8090
URL="http://localhost:$PORT/"
IVY_HOME="$HOME/.claude/skills/ivy"
CURL=/usr/bin/curl

if ! "$CURL" -s -o /dev/null --max-time 2 "$URL" 2>/dev/null; then
  # serve.sh(exec python3 ivy-serve.py)を SIGHUP 無視で detach ── app 終了で落ちない。
  nohup /bin/sh "$IVY_HOME/.ivy/serve.sh" "$PORT" >/tmp/ivy-app-serve.log 2>&1 &
  i=0
  while [ $i -lt 40 ]; do
    "$CURL" -s -o /dev/null --max-time 1 "$URL" 2>/dev/null && break
    sleep 0.25
    i=$((i + 1))
  done
fi

CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE="$HOME/.ivy-app-chrome"   # 専用プロファイル = 独立した app window / identity
# Chrome を「子」で起動して wait ── exec しない。exec すると Ivy プロセスが即消えて
# LaunchServices が app 即終了と誤認し open -a が -10669 を返す。子+wait なら Ivy は
# window が開いている間 app として生き、window を閉じると綺麗に終わる。
"$CHROME" --app="$URL" --user-data-dir="$PROFILE" \
  --no-first-run --no-default-browser-check &
wait $!
