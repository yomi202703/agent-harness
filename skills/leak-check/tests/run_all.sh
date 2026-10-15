#!/bin/sh
# leak-check の A/B suite を全部走らせ、suite ごとの最終行だけを並べる。hook か scanner を触ったらこれ。
# 7 本は見ている層が違う ── prepush は経路、prepush_reach は push 集合を独立 oracle と突き合わせた走査集合、scan は走査集合と宣言ファイル、detectors は検出器そのもの、
# dataok は .leak-dataok の ack、dumpgrep は object dump を grep する手順、doctor は配線(hook・scanner の解決・宣言ファイル)。どれか 1 本の pass を
# 他の層の証明に読まない。GAP は既知の穴の数(赤ではない)。CLOSED か MISS があれば exit 1。
here="$(cd "$(dirname "$0")" && pwd)"
rc=0
for s in ab_detectors ab_scan ab_prepush ab_prepush_reach ab_dataok ab_dumpgrep ab_doctor; do
  out="$(sh "$here/$s.sh" 2>&1)"; r=$?
  printf '%-17s %s\n' "$s" "$(printf '%s\n' "$out" | tail -1)"
  if [ "$r" != 0 ]; then
    rc=1
    printf '%s\n' "$out" | grep -E '^(MISS|CLOSED)' | sed 's/^/    /'
  fi
done
# The write boundary is a macOS contract; other hosts retain the seven suites.
if [ "$(uname -s)" = Darwin ]; then
  out="$(python3 -B "$here/test_no_writes_cleanup.py" 2>&1)"; r=$?
  printf '%-17s %s\n' cleanup "$(printf '%s\n' "$out" | tail -1)"
  if [ "$r" != 0 ]; then
    rc=1
    printf '%s\n' "$out"
  fi
  out="$(python3 "$here/no_writes.py" 2>&1)"; r=$?
  printf '%-17s %s\n' no_writes "$(printf '%s\n' "$out" | tail -1)"
  if [ "$r" != 0 ]; then
    rc=1
    printf '%s\n' "$out"
  fi
fi
exit $rc
