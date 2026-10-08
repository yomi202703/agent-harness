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

# --- 走査集合の自己照合(第二経路)。SKILL.md が人に求めていた
# 「git ls-files -z | tr -cd '\0' | wc -c と 列挙 N を照合せよ」を計器が毎回やる。
# 照合 NG は試験の継ぎ目 LEAK_SCAN_EXPECT_N でしか作れない(同じ git が2形式で違う数を返す故障は再現できない)。
newrepo c_a; printf '顧客: 取引先\n' > doc.md; printf 'x\n' > 'メモ 控え.md'; git add doc.md .gitignore 'メモ 控え.md'; git commit -qm x
runscan "$ROOT/c_a" --tracked
chk="$(printf '%s\n' "$out" | grep -c '照合: 第二経路.*も 3 件 ── 列挙は一致')"
report "C-A tracked の照合行(3=3)" 1 "$chk" "$GATE / $SS"
out="$(cd "$ROOT/c_a" && LEAK_SCAN_EXPECT_N=4 sh "$SCAN" --tracked 2>&1)"; RC=$?
GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
report "C-B 第二経路が合わなければ error" "GATE: error" "$GATE" "rc=$RC"
newrepo c_c; printf 'x\n' > a.md; git add a.md .gitignore; git commit -qm x; git mv a.md b.md
runscan "$ROOT/c_c" --staged
chk="$(printf '%s\n' "$out" | grep -c '照合: 第二経路.*も 1 件 ── 列挙は一致')"
report "C-C staged の rename は両経路で 1" 1 "$chk" "$GATE / $SS"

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

# --- denyexempt が実際に global の語を外せるか。
# E-A は「repo の語は外せない」という隣の不変条件で代用していて、denyexempt が存在する理由
# そのもの(global の語を1つの repo だけ外す)には 2026-07-30 までセルが無かった。その空白を
# 通って、宣言の membership だけ case を畳まない欠陥が出荷された(d-ah-20260730-057)。
# global 側は skill 直下の .leak-denylist なので、scanner を写して合成の global を隣に置く。
gtest() { # $1 名前 / $2 global に置く語 / $3 repo が exempt に書く語
  g="$ROOT/$1"; mkdir -p "$g/skill" "$g/repo"
  cp "$SCAN" "$(dirname "$SCAN")/leak_scan.py" "$g/skill/"
  printf '%s\n' "$2" > "$g/skill/.leak-denylist"
  cd "$g/repo" || exit 1
  git init -q .; git config core.hooksPath /dev/null
  git config user.email a@example.invalid; git config user.name a
  printf '.leak-deny*\n' > .gitignore
  printf '%s\n' "$3" > .leak-denyexempt
  printf 'legitimate here: %s\n' "$2" > doc.md
  git add -A >/dev/null 2>&1
  out="$(sh "$g/skill/leak_scan.sh" --staged 2>&1)"; RC=$?
  printf '\n##### %s\n%s\n' "$g" "$out" >> "$ROOT/scan.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  [ "$RC" = 0 ] && V=pass || V=fail
}
gtest g_a 'ZZTanaka' 'ZZTanaka'
report "G-A global の語を逐語で外せる" pass "$V" "$GATE"
gtest g_b 'ZZTanaka' 'zztanaka'
report "G-B 大小だけ違う宣言でも外せる" pass "$V" "$GATE"
gtest g_c 'ZZTanaka' 'ZZSomeoneElse'
report "G-C 別語の宣言では外れない" fail "$V" "$GATE"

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

# --- linked worktree(2026-07-30 に語入り blob の着地を実測して閉じた)。
# gitignore される宣言は作業ツリー根に置くと linked worktree から消える。git common dir は
# 通常配置でも --separate-git-dir でも両 worktree から同一値を返す唯一のアンカー。
wtrepo() { # $1 名前 / $2 宣言の置き場 common|old
  r="$ROOT/$1"; mkdir -p "$r"; cd "$r" || exit 1
  git init -q main; cd main || exit 1
  git config core.hooksPath /dev/null
  git config user.email a@example.invalid; git config user.name a
  printf '.leak-denylist\n' > .gitignore
  printf 'x\n' > base.txt; git add -A; git commit -qm base
  if [ "$2" = common ]; then
    printf '%s\n' "$TERM_A" > "$(git rev-parse --git-common-dir)/leak-denylist"
  else
    printf '%s\n' "$TERM_A" > .leak-denylist
  fi
  git worktree add -q ../wt -b wtb
  cd ../wt || exit 1
}
wtrepo w_a common; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md
runscan "$ROOT/w_a/wt" --staged; report "W-A common 宣言/worktree に語あり" fail "$V" "$GATE"
wtrepo w_b common; printf '顧客: 取引先\n' > doc.md; git add doc.md
runscan "$ROOT/w_b/wt" --staged; report "W-B common 宣言/worktree に語なし" pass "$V" "$GATE"
wtrepo w_c old; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md
runscan "$ROOT/w_c/wt" --staged
scope_line="$(printf '%s\n' "$out" | grep -c 'DENY-SCOPE')"
report "W-C 旧位置のみ/届かないと言うか" 1 "$scope_line" "$GATE"
wtrepo w_d common; printf '顧客: %s\n' "$TERM_A" > doc.md; git add doc.md
runscan "$ROOT/w_d/wt" --staged
scope_line="$(printf '%s\n' "$out" | grep -c 'DENY-SCOPE')"
report "W-D common にあれば黙る" 0 "$scope_line" "$GATE"

echo ""
echo "OK $pass / MISS $fail"
[ "$fail" = 0 ] || exit 1
