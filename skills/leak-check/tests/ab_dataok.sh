#!/bin/sh
# .leak-dataok と DATAFILE_TEXT 分離の A/B。
# 対照にする既知欠陥: csv が「binary データ」の名で warn され、確認済みでも毎 commit
# 再点灯し続けた(ack の器が無かった)。ack は blob oid 固定 ── path だけの ack は
# 「いつの中身を確認したか」を失い、次の変更を黙って通す。
set -u
SCAN="$(cd "$(dirname "$0")/.." && pwd)/leak_scan.sh"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'
rm -rf "$ROOT"; mkdir -p "$ROOT"
pass=0; fail=0
report() {
  if [ "$2" = "$3" ]; then pass=$((pass+1)); m="OK  "; else fail=$((fail+1)); m="MISS"; fi
  printf '%s  %-40s 期待=%-4s 実際=%-4s | %s\n' "$m" "$1" "$2" "$3" "$4"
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
  case $RC in 0) V=pass;; 2) V=err;; *) V=fail;; esac
}
oid_of() { git -C "$1" rev-parse ":$2"; }

echo "=== leak_scan .leak-dataok / DATAFILE_TEXT A/B ==="

# --- csv は binary ではなくテキストの名で warn される
newrepo d_a; printf 'q,a\n質問1,回答1\n' > data.csv; git add data.csv .gitignore
runscan "$ROOT/d_a" --staged
T="$(printf '%s\n' "$out" | grep -c 'DATAFILE_TEXT')"
B="$(printf '%s\n' "$out" | grep -c 'binary データ.*data.csv')"
report "D-A csv は DATAFILE_TEXT で warn" "pass" "$V" "$GATE"
report "D-A' ラベルが text 側にある" "1" "$( [ "$T" -ge 1 ] && echo 1 || echo 0 )" "TEXT行=$T binary行=$B"

# --- 正しい oid の ack で warn が消えて pass になる
newrepo d_b; printf 'q,a\n質問1,回答1\n' > data.csv; git add data.csv .gitignore
OID="$(oid_of "$ROOT/d_b" data.csv | cut -c1-12)"
printf 'data.csv %s\n' "$OID" > "$ROOT/d_b/.leak-dataok"
runscan "$ROOT/d_b" --staged
K="$(printf '%s\n' "$out" | grep -c '\[DATAOK\]')"
report "D-B ack 済み csv は GATE: pass" "pass" "$V" "$GATE"
report "D-B' 抑制が [DATAOK] で見える" "1" "$( [ "$K" -ge 1 ] && echo 1 || echo 0 )" "DATAOK行=$K"

# --- 中身が変わると oid が外れて warn が再点灯する
newrepo d_c; printf 'q,a\n質問1,回答1\n' > data.csv; git add data.csv .gitignore
OID="$(oid_of "$ROOT/d_c" data.csv | cut -c1-12)"
printf 'data.csv %s\n' "$OID" > "$ROOT/d_c/.leak-dataok"
printf 'q,a\n質問1,回答1\n質問2,回答2\n' > data.csv; git add data.csv
runscan "$ROOT/d_c" --staged
W="$(printf '%s\n' "$out" | grep -c 'oid と不一致')"
report "D-C 変更後は warn 再点灯" "pass" "$V" "$GATE(warnで通るがwarn行あり)"
report "D-C' 不一致の理由が出る" "1" "$( [ "$W" -ge 1 ] && echo 1 || echo 0 )" "不一致行=$W"
G2="$(printf '%s\n' "$out" | grep -o 'GATE: warn' | tail -1)"
report "D-C'' 結末は GATE: warn" "GATE: warn" "${G2:-none}" "変更を黙って通さない"

# --- ack 済みでも中身の検出器は走る(denylist 語入り csv は fail)
newrepo d_d; printf 'q,a\n顧客,%s\n' "$TERM_A" > data.csv; git add data.csv .gitignore
OID="$(oid_of "$ROOT/d_d" data.csv | cut -c1-12)"
printf 'data.csv %s\n' "$OID" > "$ROOT/d_d/.leak-dataok"
runscan "$ROOT/d_d" --staged
report "D-D ack 済みでも DENY 語で fail" "fail" "$V" "$GATE"

# --- binary(xlsx)の宣言は error で拒否
newrepo d_e; printf 'x\n' > doc.md; git add doc.md .gitignore
printf 'data.xlsx 0123456789ab\n' > "$ROOT/d_e/.leak-dataok"
runscan "$ROOT/d_e" --staged
report "D-E xlsx の宣言は GATE: error" "err" "$V" "$GATE"

# --- path だけ(oid なし)の宣言は error で拒否
newrepo d_f; printf 'x\n' > doc.md; git add doc.md .gitignore
printf 'data.csv\n' > "$ROOT/d_f/.leak-dataok"
runscan "$ROOT/d_f" --staged
report "D-F oid 無し宣言は GATE: error" "err" "$V" "$GATE"

# --- 走査集合に居ない宣言は staged では黙る(触っていない file の宣言を毎 commit
#     stale と呼ぶと警告を読む習慣が死ぬ ── hr-agent で実測 2026-08-07)。
#     全数走査(--tracked)でだけ「集合に居ない」stale を報告する。
newrepo d_g; printf 'q,a\n質問1,回答1\n' > data.csv; git add data.csv .gitignore
printf 'gone.csv 0123456789ab\n' > "$ROOT/d_g/.leak-dataok"
runscan "$ROOT/d_g" --staged
S="$(printf '%s\n' "$out" | grep -c 'STALE-DATAOK')"
report "D-G staged では stale 沈黙" "pass" "$V" "$GATE"
report "D-G' staged に STALE 行なし" "0" "$S" "stale行=$S"
git -C "$ROOT/d_g" -c core.hooksPath=/dev/null commit -qm x >/dev/null 2>&1
runscan "$ROOT/d_g" --tracked
S="$(printf '%s\n' "$out" | grep -c 'STALE-DATAOK')"
report "D-G'' tracked で stale 報告" "1" "$( [ "$S" -ge 1 ] && echo 1 || echo 0 )" "stale行=$S / $GATE"

# --- xlsx の warn は従来どおり(binary 側は dataok の対象外のまま warn)
newrepo d_h; printf 'PK\003\004dummy' > data.xlsx; git add data.xlsx .gitignore
runscan "$ROOT/d_h" --staged
X="$(printf '%s\n' "$out" | grep -c 'binary データ')"
report "D-H xlsx は binary warn のまま" "pass" "$V" "$GATE"
report "D-H' binary の名指しが残る" "1" "$( [ "$X" -ge 1 ] && echo 1 || echo 0 )" "binary行=$X"

echo
echo "結果: pass=$pass fail=$fail  (log: $ROOT/scan.log)"
[ "$fail" = 0 ]
