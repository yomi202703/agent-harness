#!/bin/sh
# leak_scan.sh doctor / install の A/B。配線を読む・配線する層 ── 走査は見ない。
# scanner・hooks・.leak-denylist.example を一時 dir に写して走らせる(install が global denylist を
# 初期化する経路を、本物の global を触らずに見るため)。global/system の git config は切る ──
# machine の core.hooksPath が cell の答えを変えないように。
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'
rm -rf "$ROOT"; mkdir -p "$ROOT/skill/hooks"
cp "$SRC/leak_scan.sh" "$SRC/leak_scan.py" "$SRC/.leak-denylist.example" "$ROOT/skill/"; cp "$SRC/hooks/pre-commit" "$SRC/hooks/pre-push" "$ROOT/skill/hooks/"
SKILL="$(cd "$ROOT/skill" && pwd -P)"; SCAN="$SKILL/leak_scan.sh"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
pass=0; fail=0
report() {
  if [ "$2" = "$3" ]; then pass=$((pass+1)); m="OK  "; else fail=$((fail+1)); m="MISS"; fi
  printf '%s  %-38s 期待=%-6s 実際=%-6s | %s\n' "$m" "$1" "$2" "$3" "$4"
}
newrepo() { # name ── hooksPath は設定しない(配線そのものが対象)
  r="$ROOT/$1"; mkdir -p "$r"; cd "$r" || exit 1
  git init -q .; git config user.email a@example.invalid; git config user.name a
  printf '%s\n' "$TERM_A" > .leak-denylist; printf '.leak-denylist\n' > .gitignore
}
run() { # repo subcmd [args] ── out/RC/LAST
  r="$1"; shift
  out="$(cd "$r" && sh "$SCAN" "$@" 2>&1)"; RC=$?
  printf '\n##### %s %s\n%s\n' "$r" "$*" "$out" >> "$ROOT/doctor.log"
  LAST="$(printf '%s\n' "$out" | grep -o '^DOCTOR: [a-z]*\|^INSTALL: [a-z]*' | tail -1)"
}
has() { printf '%s\n' "$out" | grep -c -- "$1"; }

echo "=== leak_scan doctor / install A/B ==="

# --- 素の repo: hook 不在は FAIL
newrepo d_a; run "$ROOT/d_a" doctor
report "D-A 素の repo は attention(rc 1)" 1 "$RC" "$LAST"
report "D-A pre-commit 不在を名指し" 1 "$(has 'FAIL  pre-commit: 不在')" "$LAST"
report "D-A global denylist 未初期化を言う" 1 "$(has 'denylist(global): 未初期化')" "$LAST"

# --- install: hooksPath を張り、global denylist を .example から作り、doctor が ok
run "$ROOT/d_a" install
report "D-B install → doctor ok(rc 0)" 0 "$RC" "$LAST"
hp="$(cd "$ROOT/d_a" && git config --local --get core.hooksPath)"
report "D-B core.hooksPath = skill/hooks" "$SKILL/hooks" "$(cd "$hp" && pwd -P)" "$LAST"
report "D-B global denylist を作った" 1 "$(has 'global denylist を .leak-denylist.example から作成')" "$([ -f "$SKILL/.leak-denylist" ] && echo file=yes || echo file=no)"
report "D-B scanner の解決先を名指し" 1 "$(has 'scanner: .*skill/leak_scan.sh(--records-from 対応)')" "$LAST"
report "D-B hook は canonical" 2 "$(has 'leak-check の hook(canonical)')" "$LAST"
run "$ROOT/d_a" install
report "D-C 再 install は変更なし(冪等)" 1 "$(has 'core.hooksPath は既に leak-check の hooks ── 変更なし')" "$LAST rc=$RC"

# --- 配線が本当に効くか: install 後の commit を語入りで止め、語なしで通す
cd "$ROOT/d_a" && printf '顧客: %s\n' "$TERM_A" > doc.md && git add doc.md .gitignore
git commit -qm x >/dev/null 2>&1; report "D-D 語入り commit は hook が止める" 1 "$?" "$(git log --oneline 2>/dev/null | wc -l | tr -d ' ') commits"
printf '顧客: 取引先\n' > doc.md && git add doc.md
git commit -qm x >/dev/null 2>&1; report "D-D 語なし commit は通る" 0 "$?" "$(git log --oneline | wc -l | tr -d ' ') commits"

# --- --copy: .git/hooks へ写す。別 tool の hook は上書きしない
newrepo d_e; run "$ROOT/d_e" install --copy
report "D-E --copy → doctor ok" 0 "$RC" "$LAST"
report "D-E .git/hooks/pre-push が実行可" 1 "$([ -x "$ROOT/d_e/.git/hooks/pre-push" ] && echo 1 || echo 0)" "$LAST"
report "D-E 写しと分かる" 2 "$(has 'leak-check の hook の写し')" "$LAST"
newrepo d_f; mkdir -p .git/hooks; printf '#!/bin/sh\nexit 0\n' > .git/hooks/pre-commit; chmod +x .git/hooks/pre-commit
run "$ROOT/d_f" install --copy
report "D-F 別 tool の hook は上書きしない(rc 1)" 1 "$RC" "$(has '上書きしない')"
report "D-F 別 tool の hook が無傷" "#!/bin/sh" "$(head -1 "$ROOT/d_f/.git/hooks/pre-commit")" "$LAST"
run "$ROOT/d_f" doctor
report "D-F doctor は「leak-check ではない」と言う" 1 "$(has 'pre-commit: 在るが leak-check ではない')" "$LAST"

# --- 既存の core.hooksPath: 別 tool なら触らず rc 1、leak-check へ委譲する hook なら触らず rc 0
newrepo d_g; mkdir -p "$ROOT/d_g/other"; printf '#!/bin/sh\nexit 0\n' > "$ROOT/d_g/other/pre-commit"; chmod +x "$ROOT/d_g/other/pre-commit"
git config core.hooksPath other; run "$ROOT/d_g" install
report "D-G 別 tool の hooksPath は上書きしない" 1 "$RC" "$(has '上書きしない') hooksPath=$(git config --local --get core.hooksPath)"
newrepo d_h; mkdir -p "$ROOT/d_h/mine"
# 実物の dispatcher(agent-harness の scripts/git-hooks)と同じく、本文が leak-check を名指す
for h in pre-commit pre-push; do printf '#!/bin/sh\n# delegate to the leak-check hook\nexec sh "%s/hooks/%s" "$@"\n' "$SKILL" "$h" > "$ROOT/d_h/mine/$h"; chmod +x "$ROOT/d_h/mine/$h"; done
git config core.hooksPath mine; run "$ROOT/d_h" install
report "D-H 委譲する hooksPath は触らず ok" 0 "$RC" "$(has '委譲する hook が在る ── 触らない')"
report "D-H doctor は委譲と分類" 2 "$(has 'ok    pre-.*: leak-check へ委譲する hook')" "$LAST"

# --- 宣言ファイルの故障: denylist を追跡してしまった / denyexempt に re: 行
newrepo d_i; printf '\n' > .gitignore; git add .gitignore .leak-denylist; git config core.hooksPath "$SKILL/hooks"
run "$ROOT/d_i" doctor
report "D-I tracked な denylist は FAIL" 1 "$(has 'FAIL  denylist(repo 旧位置): .leak-denylist が tracked')" "$LAST rc=$RC"
newrepo d_j; printf 're:.*\n' > .leak-denyexempt; git config core.hooksPath "$SKILL/hooks"
run "$ROOT/d_j" doctor
report "D-J denyexempt の re: 行は FAIL" 1 "$(has 'FAIL  denyexempt: re: 行がある')" "$LAST rc=$RC"

# --- identity: 個人 email は FAIL、allowEmail で ok。email そのものは印字しない
MAIL_P="someone@$(printf 'real%s' domain).jp"   # 合成の個人 email(検出器を避けて組み立てる)
newrepo d_k; git config core.hooksPath "$SKILL/hooks"; git config user.email "$MAIL_P"
run "$ROOT/d_k" doctor
report "D-K 個人 email は FAIL" 1 "$(has 'FAIL  identity: author に個人 email')" "$LAST rc=$RC"
report "D-K email そのものは印字しない" 0 "$(has "$MAIL_P")" "$LAST"
git config leak-check.allowEmail true; run "$ROOT/d_k" doctor
report "D-K allowEmail で ok" 0 "$RC" "$(has 'allowEmail で許可済み')"

# --- opt-out の印は warn 止まり(owner の宣言)
newrepo d_l; git config core.hooksPath "$SKILL/hooks"; touch .git/leak-check-optout
run "$ROOT/d_l" doctor
report "D-L opt-out は warn で rc 0" 0 "$RC" "$(has 'warn  opt-out:') $LAST"

# --- repo の外
mkdir -p "$ROOT/norepo"; run "$ROOT/norepo" doctor
report "D-M repo の外は error(rc 2)" 2 "$RC" "$LAST"

echo ""
echo "OK $pass / MISS $fail"
[ "$fail" = 0 ] || exit 1
