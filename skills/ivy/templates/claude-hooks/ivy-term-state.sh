#!/bin/sh
# ivy:claude-term-hook ── Claude Code hook が呼ぶ状態レポータ(canonical 生成物・手写しコピー禁止)。
# 常設 claude 端末の working/waiting を workbench の完了 glow に届けるための唯一の書き手。
#
#   引数 $1 = state('working' | 'waiting')。settings.json が hook イベントごとに固定で渡す。
#   端末名 = 環境変数 IVY_TERM_NAME(ivy-serve が claude 起動時に注入)。
#   出力 = ${HOME}/.ivy-term-state/<name>.json = {"name","state","at"}(原子的 write)。
#
# 設計上の不変条件:
# - IVY_TERM_NAME 未設定(= ivy 管理外の claude ── ADE worker / 素の対話 claude 等)では
#   何もせず exit 0。これで hook を仕込んだ settings を共有しても他の claude 挙動を変えない。
# - Claude Code は hook JSON を stdin で渡すが使わない(読まず捨てる)。exit 0 = 非ブロック。
# - 副作用は state file 1個のみ。失敗しても常に exit 0(claude のターンを止めない)。
state="$1"
[ -n "$IVY_TERM_NAME" ] || exit 0
case "$state" in
  working|waiting) ;;
  *) exit 0 ;;
esac
name="$IVY_TERM_NAME"
# name 検証(パストラバーサル封じ ── ivy の端末名規約 [a-z0-9_-] 以外は書かない)
case "$name" in
  *[!a-z0-9_-]*) exit 0 ;;
  "") exit 0 ;;
esac
dir="${HOME}/.ivy-term-state"
mkdir -p "$dir" 2>/dev/null || exit 0
f="${dir}/${name}.json"
tmp="${f}.$$"
if printf '{"name":"%s","state":"%s","at":%s}\n' "$name" "$state" "$(date +%s)" > "$tmp" 2>/dev/null; then
  mv "$tmp" "$f" 2>/dev/null || rm -f "$tmp" 2>/dev/null
fi
exit 0
