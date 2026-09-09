#!/bin/sh
# 内容検出器の A/B。ab_scan.sh が走査集合と宣言ファイルを見るのに対し、こちらは
# HOMEPATH / SECRET / EMAIL / DATAFILE そのものが「語を入れた検体で撃ち、抜いただけの
# 検体で黙る」かを見る。片側だけの試験は、検出できたのか何も見ていないのかを区別しない。
#
# ここに在るのは現時点で通る対照だけ。既知の穴に当たる形は、それを閉じる commit で
# 同時に足す ── 赤い suite は他の作業の gate に使えないため。
set -u
SCAN="$(cd "$(dirname "$0")/.." && pwd)/leak_scan.sh"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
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
  printf '.leak-denylist\n' > .gitignore
  [ -n "${2:-}" ] && printf '%s\n' "$2" > .leak-denylist
  return 0
}
# DENY の A/B。宣言する語と本文の語を別に渡せる ── 綴りが違っても当たるか、が対照の主題。
# $1 ラベル / $2 denylist に置く語 / $3 撃つべき本文 / $4 撃つべきでない本文
deny_pair() {
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "d${n}_a" "$2"; printf '%s\n' "$3" > doc.md; git add -A >/dev/null 2>&1
  runscan "$ROOT/d${n}_a" --staged; report "$1 (当たるべき)" fail "$V" "$GATE"
  newrepo "d${n}_b" "$2"; printf '%s\n' "$4" > doc.md; git add -A >/dev/null 2>&1
  runscan "$ROOT/d${n}_b" --staged; report "$1 (当たるべきでない)" pass "$V" "$GATE"
}
runscan() { # repo mode
  out="$(cd "$1" && sh "$SCAN" "$2" 2>&1)"; RC=$?
  printf '\n##### %s %s\n%s\n' "$1" "$2" "$out" >> "$ROOT/scan.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  [ "$RC" = 0 ] && V=pass || V=fail
}
# A/B 一組。$1 ラベル / $2 語ありの本文 / $3 語を抜いただけの本文 / $4 ファイル名
pair() {
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "${n}_a"; printf '%s\n' "$2" > "$4"; git add -A >/dev/null 2>&1
  runscan "$ROOT/${n}_a" --staged; report "$1 (語あり)" fail "$V" "$GATE"
  newrepo "${n}_b"; printf '%s\n' "$3" > "$4"; git add -A >/dev/null 2>&1
  runscan "$ROOT/${n}_b" --staged; report "$1 (語なし)" pass "$V" "$GATE"
}

# 検体はここで組み立てる。撃つ側の検体は定義上その語を持つので、行末に理由つきの
# `leak-ok` を置く(SKILL.md「detector 自身の synthetic fixture」)。placeholder へ
# 置き換えると検体が撃たなくなり、A/B が成立しない ── だから抑制であって置換ではない。
# 実行時に走査されるのは scratch repo へ書き出した側なので、この抑制は cell を弱めない。
HP_POSIX_A='root: /Users/realuser/work/x'                    # leak-ok: 合成 HOMEPATH 検体
HP_POSIX_B='root: ~/work/x'
HP_LINUX_A='root: /home/realuser/work/x'                     # leak-ok: 合成 HOMEPATH 検体
HP_LINUX_B='root: ~/work/x'
HP_WIN_A='root: C:\Users\realuser\work'                      # leak-ok: 合成 HOMEPATH 検体
HP_WIN_B='root: %USERPROFILE%\work'
HP_JSON_POSIX_A='{"root": "\/Users\/realuser\/work\/x"}'      # leak-ok: 合成 HOMEPATH 検体
HP_JSON_POSIX_B='{"root": "~\/work\/x"}'
HP_JSON_LINUX_A='{"root": "\/home\/realuser\/work\/x"}'       # leak-ok: 合成 HOMEPATH 検体
HP_JSON_LINUX_B='{"root": "~\/work\/x"}'
SK_A='key = "sk-0123456789abcdefghij"'                       # leak-ok: 合成 SECRET 検体
SK_B='key = "sk-REDACTED"'
GH_A='token = "ghp_0123456789012345678901234567890123"'      # leak-ok: 合成 SECRET 検体
GH_B='token = "ghp_REDACTED"'
AWS_A='aws = "AKIA0123456789ABCDEF"'                         # leak-ok: 合成 SECRET 検体
AWS_B='aws = "AKIA_REDACTED"'
PEM_A='-----BEGIN RSA PRIVATE KEY-----'                      # leak-ok: 合成 SECRET 検体
PEM_B='-----BEGIN CERTIFICATE-----'
ASSIGN_A='password: "hunter2-hunter2-hunter2"'               # leak-ok: 合成 SECRET 検体
ASSIGN_B='password: "<REDACTED>"'
MAIL_A='contact: someone@realdomain.jp'                      # leak-ok: 合成 EMAIL 検体
MAIL_B='contact: someone@example.com'
# 2026-07-30 に閉じた3形。撃たない側は placeholder(PLACEHOLDER_VAL が落とす)。
PAT_A='token=github_pat_11AAAAAAA01234567890123456789'       # leak-ok: 合成 SECRET 検体
PAT_B='token=github_pat_REDACTED'
PROJ_A='key = "sk-proj-abcdefghijklmnopqrstuvwxyz012345"'    # leak-ok: 合成 SECRET 検体
PROJ_B='key = "sk-proj-REDACTED"'
ENV_A='PASSWORD=hunter2hunter2hunter2'                       # leak-ok: 合成 SECRET 検体
ENV_B='PASSWORD=changeme'
# 引用符なし代入の誤検出側。式への代入は secret ではない ── 最初の実装は追跡面で
# `token = uuid.uuid4().hex` 等を10件撃ったので、値側を式の入らない charset に絞った。
# 変えるのは値の形だけ(literal か式か)。変数名も空白も揃える ── 二つ以上動かすと
# 「式と literal を見分けた」ではなく「無関係な2行が想定どおりに落ちた」しか言えない。
EXPR_A='token = SOMELONGLITERALVALUE123'                     # leak-ok: 合成 SECRET 検体
EXPR_B='token = uuid.uuid4().hex'

echo "=== 内容検出器 A/B (HOMEPATH / SECRET / EMAIL / DATAFILE) ==="

# --- HOMEPATH: 根付きの絶対 home と、相対化しただけの同じ行
pair "HOMEPATH posix"   "$HP_POSIX_A" "$HP_POSIX_B" doc.md
pair "HOMEPATH linux"   "$HP_LINUX_A" "$HP_LINUX_B" doc.md
pair "HOMEPATH windows" "$HP_WIN_A"   "$HP_WIN_B"   doc.md
pair "HOMEPATH json-escape posix" "$HP_JSON_POSIX_A" "$HP_JSON_POSIX_B" doc.md
pair "HOMEPATH json-escape linux" "$HP_JSON_LINUX_A" "$HP_JSON_LINUX_B" doc.md

# --- SECRET: 語彙ごとに1組。撃たない側は形だけ残して値を抜く
pair "SECRET sk- key"          "$SK_A"     "$SK_B"     conf.py
pair "SECRET gh token"         "$GH_A"     "$GH_B"     conf.py
pair "SECRET AWS key"          "$AWS_A"    "$AWS_B"    conf.py
pair "SECRET PEM"              "$PEM_A"    "$PEM_B"    key.pem
pair "SECRET 引用符つき代入"   "$ASSIGN_A" "$ASSIGN_B" conf.yml

pair "SECRET fine-grained PAT" "$PAT_A"    "$PAT_B"    conf.env
pair "SECRET sk-proj- 形"      "$PROJ_A"   "$PROJ_B"   conf.py
pair "SECRET 引用符なし代入"   "$ENV_A"    "$ENV_B"    conf.env
pair "SECRET 式は secret でない" "$EXPR_A" "$EXPR_B"   app.py

# --- EMAIL: 実アドレスと、除外側に落ちるアドレス
pair "EMAIL 実アドレス"        "$MAIL_A"   "$MAIL_B"   doc.md

# --- DATAFILE: 名前で拾う側。拡張子だけを替えた同じ中身
#     DATAFILE は warn(exit 0)なので gate ではなく検出行の有無で見る
# csv は 2026-08-07 から DATAFILE_TEXT(走査済みテキスト)として名指しされる ──
# binary の名で報告しない。名指し自体の有無をここで固定する。
newrepo datafile_a; printf 'a,b\n1,2\n' > sheet.csv; git add -A >/dev/null 2>&1
runscan "$ROOT/datafile_a" --staged
d_hit="$(printf '%s\n' "$out" | grep -c '^\[DATAFILE_TEXT\]')"
report "DATAFILE 拡張子あり (検出行)" 1 "$d_hit" "$GATE"
newrepo datafile_b; printf 'a,b\n1,2\n' > sheet.txt; git add -A >/dev/null 2>&1
runscan "$ROOT/datafile_b" --staged
d_hit="$(printf '%s\n' "$out" | grep -c '^\[DATAFILE\]')"
report "DATAFILE 拡張子なし (検出行)" 0 "$d_hit" "$GATE"
# csv は名前で warn しつつ中身も読む(2026-07-30 に閉じた)。名指しは続くので、
# 対照は GATE ではなく「中の検出器が当たるか」で見る。
newrepo datafile_c; printf 'name,mail\nfoo,someone@realdomain.jp\n' > s.csv   # leak-ok: 合成 EMAIL 検体
git add -A >/dev/null 2>&1
runscan "$ROOT/datafile_c" --staged; report "DATAFILE csv の中身を読む" fail "$V" "$GATE"
newrepo datafile_d; printf 'name,mail\nfoo,someone@example.com\n' > s.csv
git add -A >/dev/null 2>&1
runscan "$ROOT/datafile_d" --staged; report "DATAFILE csv 語なしは warn 止まり" pass "$V" "$GATE"

# --- DENY: 宣言と本文で綴りが揃わない形。どちらも 2026-07-30 に素通りを実測して閉じた。
#     正規形は python 側で作る(shell リテラルに NFD を書くと編集で壊れるため)。
NFC_TERM="$(python3 -c 'import unicodedata;print(unicodedata.normalize("NFC","薔薇ガ丘"))')"
NFD_TERM="$(python3 -c 'import unicodedata;print(unicodedata.normalize("NFD","薔薇ガ丘"))')"
deny_pair "DENY case を畳む" 'ZZTanaka' 'user zztanaka owns this' 'user someone owns this'
deny_pair "DENY NFC宣言/NFD本文" "$NFC_TERM" "顧客: $NFD_TERM" '顧客: 別会社'
deny_pair "DENY NFD宣言/NFC本文" "$NFD_TERM" "顧客: $NFC_TERM" '顧客: 別会社'

echo ""
echo "OK $pass / MISS $fail"
[ "$fail" = 0 ] || exit 1
