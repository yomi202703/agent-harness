#!/bin/sh
# leak_scan.sh の --staged / --tracked A/B。
# 直した既知欠陥を、そのまま対照にする:
#   (a) staged は作業ツリーでなく blob を読む ── commit 後に手元で消しても remote には届く
#   (b) 非 ASCII path が quotePath で escape され、走査集合から黙って落ちる
set -u
SCAN="$(cd "$(dirname "$0")/.." && pwd)/leak_scan.sh"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'
rm -rf "$ROOT"; mkdir -p "$ROOT"
pass=0; fail=0
report() {
  if [ "$2" = "$3" ]; then pass=$((pass+1)); m="OK  "; else fail=$((fail+1)); m="MISS"; fi
  printf '%s  %-34s 期待=%-4s 実際=%-4s | %s\n' "$m" "$1" "$2" "$3" "$4"
}
newrepo() {
  r="$ROOT/$1"; mkdir -p "$r"; cd "$r" || exit 1
  git init -q .; git config core.hooksPath /dev/null
  git config user.email a@example.invalid; git config user.name a
  printf '%s\n' "$TERM_A" > .leak-denylist
  printf '.leak-denylist\n' > .gitignore
}
runscan() { # repo mode
  out="$(cd "$1" && sh "$SCAN" "$2" 2>&1)"; RC=$?
  printf '\n##### %s %s\n%s\n' "$1" "$2" "$out" >> "$ROOT/scan.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  SS="$(printf '%s\n' "$out" | grep -o '\[SCAN-SET\][^)]*)*' | tail -1)"
  [ "$RC" = 0 ] && V=pass || V=fail
}

echo "=== leak_scan --staged / --tracked A/B ==="

# --- staged: 語あり / 語なし
newrepo s_a; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md .gitignore
runscan "$ROOT/s_a" --staged; report "S-A staged に語あり" fail "$V" "$GATE / $SS"
newrepo s_b; printf '顧客: 取引先\n' > doc.md; git add doc.md .gitignore
runscan "$ROOT/s_b" --staged; report "S-B staged に語なし" pass "$V" "$GATE / $SS"

# --- staged なのに作業ツリーから消した(直した欠陥そのもの)
newrepo s_c; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md .gitignore
printf '顧客: 取引先\n' > doc.md          # index には語が残り、disk からは消えた
runscan "$ROOT/s_c" --staged; report "S-C index に語・disk は綺麗" fail "$V" "$GATE / $SS"

# --- 非 ASCII path(quotePath 欠陥の対照)
newrepo s_d; printf '顧客: %s\n' "$TERM_A" > '契約書 控え.md'; git add .
runscan "$ROOT/s_d" --staged; report "S-D 非ASCII path に語" fail "$V" "$GATE / $SS"

# --- tracked: 語あり / 語なし
newrepo t_a; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md .gitignore; git commit -qm x
runscan "$ROOT/t_a" --tracked; report "T-A tracked に語あり" fail "$V" "$GATE / $SS"
newrepo t_b; printf '顧客: 取引先\n' > doc.md; git add doc.md .gitignore; git commit -qm x
runscan "$ROOT/t_b" --tracked; report "T-B tracked に語なし" pass "$V" "$GATE / $SS"

# --- denylist が tracked(それ自体が漏洩)── error で止まるか
newrepo t_c; printf '顧客: 取引先\n' > doc.md
printf '\n' > .gitignore                      # denylist を無視しない = 追跡してしまう
git add doc.md .gitignore .leak-denylist; git commit -qm x
runscan "$ROOT/t_c" --tracked; report "T-C denylist を追跡してしまった" fail "$V" "$GATE"

# --- denyexempt(repo が global の語を1語だけ外す)。
# global の語がその repo では正当な場合(顧客名を持つ当の顧客 repo)に、守りを全 repo から
# 落とさずに例外を宣言できるか。newrepo は repo denylist に語を置くので、ここでは
# global を模した denylist を skill 直下でなく repo 側に持てない ── 代わりに
# 「repo denylist の語は外せない」という不変条件のほうを対照にする。
newrepo e_a; printf '顧客: %s\n' "$TERM_A" > doc.md
printf '%s\n' "$TERM_A" > .leak-denyexempt
printf '.leak-denylist\n.leak-denyexempt\n' > .gitignore
git add doc.md .gitignore
runscan "$ROOT/e_a" --staged; report "E-A repo の語は exempt で外せない" fail "$V" "$GATE"

# --- denyexempt が tracked(語そのものが PII)── error で止まるか
newrepo e_b; printf '顧客: 取引先\n' > doc.md
printf '%s\n' "$TERM_A" > .leak-denyexempt
printf '.leak-denylist\n' > .gitignore          # denyexempt を無視しない = 追跡してしまう
git add doc.md .gitignore .leak-denyexempt; git commit -qm x
runscan "$ROOT/e_b" --tracked; report "E-B denyexempt を追跡してしまった" fail "$V" "$GATE"

# --- denyexempt に re: 行(広い pattern 一発で検出器が死ぬ)── error で止まるか
newrepo e_c; printf '顧客: 取引先\n' > doc.md
printf 're:.*\n' > .leak-denyexempt
printf '.leak-denylist\n.leak-denyexempt\n' > .gitignore
git add doc.md .gitignore
runscan "$ROOT/e_c" --staged; report "E-C exempt に re: 行" fail "$V" "$GATE"

echo ""
echo "OK $pass / MISS $fail"
[ "$fail" = 0 ] || exit 1
