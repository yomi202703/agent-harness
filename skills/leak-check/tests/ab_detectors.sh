#!/bin/sh
# 内容検出器の A/B。ab_scan.sh が走査集合と宣言ファイルを見るのに対し、こちらは
# HOMEPATH / SECRET / EMAIL / DATAFILE そのものが「語を入れた検体で撃ち、抜いただけの
# 検体で黙る」かを見る。片側だけの試験は、検出できたのか何も見ていないのかを区別しない。
#
# 通る対照に加えて、既知の穴を GAP cell として持つ(下の「穴と境界」)。GAP は赤くならない ──
# 赤くなるのは穴が閉じた時(CLOSED)で、その commit で pair へ昇格する。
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

# ── 穴と境界を cell で持つ ─────────────────────────────────────────────────────
# 既知の穴(実証済み・未修正)は文章ではなく GAP cell として置く。理想の結末と今の結末を並べ、
# 今の結末なら GAP(想定どおり開いている)、理想の結末なら CLOSED(穴が閉じた)。CLOSED は赤 ──
# その commit で cell を pair へ昇格し、docs から穴を外す。閉じた穴を GAP のまま数え続けない。
gap=0; closed=0
gap_report() { # label ideal actual gate
  if [ "$3" = "$2" ]; then closed=$((closed+1)); m="CLOSED"; else gap=$((gap+1)); m="GAP   "; fi
  printf '%s %-38s 理想=%-4s 実際=%-4s | %s\n' "$m" "$1" "$2" "$3" "$4"
}
gap_hit() {   # label text file ── 語ありで撃つべきだが今は黙る(既知の見逃し)
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "g${n}"; printf '%s\n' "$2" > "$3"; git add -A >/dev/null 2>&1
  runscan "$ROOT/g${n}" --staged; gap_report "$1" fail "$V" "$GATE"
}
gap_hit_file() { # label srcfile destname ── 中身はファイルで渡す(binary・別 encoding)
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "g${n}"; cp "$2" "$3"; git add -A >/dev/null 2>&1
  runscan "$ROOT/g${n}" --staged; gap_report "$1" fail "$V" "$GATE"
}
gap_quiet() { # label text file ── 語なしで黙るべきだが今は撃つ(既知の誤検出)
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "g${n}"; printf '%s\n' "$2" > "$3"; git add -A >/dev/null 2>&1
  runscan "$ROOT/g${n}" --staged; gap_report "$1" pass "$V" "$GATE"
}
# 境界は裁定で「撃たない / 撃つ」と決めた片側の形。動かすのは修正ではなく裁定なので、cell を
# 変えるなら decisions unit を書く。期待どおりなら OK、外れたら MISS(通常の cell と同じ勘定)。
boundary() { # label text file expected(pass|fail)
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "b${n}"; printf '%s\n' "$2" > "$3"; git add -A >/dev/null 2>&1
  runscan "$ROOT/b${n}" --staged; report "$1 (境界)" "$4" "$V" "$GATE"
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

# ── GAP: 既知の穴。理想 fail・今 pass(誤検出側は理想 pass・今 fail) ──────────────
echo ""
echo "=== 既知の穴(GAP)と境界 ==="

# ── 2026-09-19 に閉じた穴(GAP cell から昇格)────────────────────────────────────
# UTF-16 本文: 既知拡張子は utf-8 として読まれて 1 文字おきに U+FFFD が挟まり、未知拡張子は
# NUL 混じりで binary skip に落ちていた。BOM 付き(LE/BE)・BOM 無し LE・未知拡張子の 3 形。
u16() { # name text encoding(utf-16 = LE+BOM / utf-16-le = BOM 無し / utf-16-be-bom)── 検体を作り path を返す
  python3 -c 'import sys; e=sys.argv[3]; b=(b"\xfe\xff"+(sys.argv[2]+"\n").encode("utf-16-be")) if e=="utf-16-be-bom" else (sys.argv[2]+"\n").encode(e); open(sys.argv[1],"wb").write(b)' "$ROOT/$1" "$2" "$3"; printf '%s' "$ROOT/$1"
}
pair_file() { # label fileA fileB destname
  n="$(printf '%s' "$1" | tr -c 'A-Za-z0-9' '_')"
  newrepo "${n}_a"; cp "$2" "$4"; git add -A >/dev/null 2>&1
  runscan "$ROOT/${n}_a" --staged; report "$1 (語あり)" fail "$V" "$GATE"
  newrepo "${n}_b"; cp "$3" "$4"; git add -A >/dev/null 2>&1
  runscan "$ROOT/${n}_b" --staged; report "$1 (語なし)" pass "$V" "$GATE"
}
pair_file "UTF-16 BOM 付き本文(secret)"   "$(u16 u16a.py "$SK_A" utf-16)"    "$(u16 u16b.py "$SK_B" utf-16)"    conf.py
pair_file "UTF-16 BE BOM 付き本文"         "$(u16 u16c.py "$SK_A" utf-16-be-bom)" "$(u16 u16d.py "$SK_B" utf-16-be-bom)" conf.py
pair_file "UTF-16 LE BOM 無し本文"         "$(u16 u16e.py "$SK_A" utf-16-le)" "$(u16 u16f.py "$SK_B" utf-16-le)" conf.py
pair_file "UTF-16 未知拡張子(sniff 経路)"  "$(u16 u16g.py "$SK_A" utf-16)"    "$(u16 u16h.py "$SK_B" utf-16)"    settings.reg
# HOMEPATH の user 名は Unicode の語構成文字。ASCII 限定だった間、日本語名のホームは行ごと clean だった。
pair "HOMEPATH 非ASCII user 名"  'root: /Users/田中太郎/work/x'  'root: ~/work/x'  doc.md   # leak-ok: 合成 HOMEPATH 検体
pair "HOMEPATH 非ASCII /home 名" 'log: /home/山田/app.log'        'log: ~/app.log'  doc.md   # leak-ok: 合成 HOMEPATH 検体
# EMAIL の除外は domain の suffix 一致。部分一致だった間、example.com を「含むだけ」の実 domain が除外側に落ちた。
pair "EMAIL 除外は suffix 一致"   'contact: someone@example.company.jp' 'contact: someone@sub.example.com' doc.md   # leak-ok: 合成 EMAIL 検体
pair "EMAIL 予約 TLD は除外"       'contact: someone@corp.testing.jp'    'contact: someone@corp.test'       doc.md   # leak-ok: 合成 EMAIL 検体
pair "EMAIL noreply は local part"  'contact: xnoreplyx@realdomain.jp'   'contact: noreply@realdomain.jp'   doc.md   # leak-ok: 合成 EMAIL 検体
# scheme 形の SSH remote URL(`ssh://git@host/path`)は scp 形(d-ah-20260726-004)と同じ shape で除外する。
# local part が git でない userinfo は撃つ側に残す。
pair "EMAIL ssh:// scheme の userinfo"  'clone: ssh://someone@realdomain.jp/owner/repo.git' 'clone: ssh://git@github.com/owner/repo.git' README.md   # leak-ok: 合成 EMAIL 検体
pair "EMAIL ssh:// port 付き"           'url: ssh://someone@realdomain.jp:22/x.git'         'url: ssh://git@github.com:22/owner/repo.git' README.md   # leak-ok: 合成 EMAIL 検体

# ── 2026-09-19 に閉じた穴: zip 容器(xlsx/docx/zip)の text member を走査する ─────────
# 以前は DATA_EXT を名前で名指しするだけで中身を読まず、sharedStrings.xml の email が素通りだった。
mkxlsx() { # path text ── 最小の xlsx(sharedStrings に text)を作る
python3 - "$1" "$2" <<'PY'
import sys, zipfile
p, mail = sys.argv[1], sys.argv[2].split(': ', 1)[1]
z = zipfile.ZipFile(p, 'w')
z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
z.writestr('xl/worksheets/sheet1.xml', '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row></sheetData></worksheet>')
z.writestr('xl/sharedStrings.xml', '<?xml version="1.0" encoding="UTF-8"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="1" uniqueCount="1"><si><t>%s</t></si></sst>' % mail)
z.close()
PY
}
mkxlsx "$ROOT/x_a.xlsx" "$MAIL_A"; mkxlsx "$ROOT/x_b.xlsx" "$MAIL_B"
pair_file "xlsx の sharedStrings(email)"  "$ROOT/x_a.xlsx" "$ROOT/x_b.xlsx" sheet.xlsx
python3 -c 'import zipfile,sys; z=zipfile.ZipFile(sys.argv[1],"w"); z.writestr("notes/conf.py", sys.argv[2]+"\n"); z.writestr("img.bin", b"\x00\x01\x02"); z.close()' "$ROOT/z_a.zip" "$SK_A"
python3 -c 'import zipfile,sys; z=zipfile.ZipFile(sys.argv[1],"w"); z.writestr("notes/conf.py", sys.argv[2]+"\n"); z.writestr("img.bin", b"\x00\x01\x02"); z.close()' "$ROOT/z_b.zip" "$SK_B"
pair_file "zip の text member(secret)"     "$ROOT/z_a.zip"  "$ROOT/z_b.zip"  bundle.zip
newrepo zipnote; cp "$ROOT/z_b.zip" bundle.zip; git add -A >/dev/null 2>&1; runscan "$ROOT/zipnote" --staged
report "zip の名指しに member の内訳" 1 "$(printf '%s\n' "$out" | grep -c 'bundle.zip  (zip 展開: text member 1 件を走査・未走査 member 1 件)')" "$GATE"

# ── 2026-09-19 に閉じた穴: submodule の中身は、記録された commit を submodule 自身の repo で走査する ──
mkinner() { # name text ── secret 入り(or なし)の inner repo を作り path を返す
  d="$ROOT/$1"; mkdir -p "$d"
  ( cd "$d" && git init -q . && git config core.hooksPath /dev/null \
    && git config user.email a@example.invalid && git config user.name a \
    && printf '%s\n' "$2" > conf.py && git add conf.py && git commit -qm inner ) >/dev/null 2>&1
  printf '%s' "$d"
}
sub_repo() { # name inner ── inner を submodule として add した親 repo(staged)
  newrepo "$1"; git -c protocol.file.allow=always submodule add -q "$2" sub >/dev/null 2>&1; git add -A >/dev/null 2>&1
}
sub_repo sub_a "$(mkinner sub_inner_a "$SK_A")"; runscan "$ROOT/sub_a" --staged
report "submodule の中身(secret) (語あり)" fail "$V" "$GATE"
report "submodule の hit を名指し" 1 "$(printf '%s\n' "$out" | grep -c '\[SUBMODULE\] sub ── GATE: fail')" "$GATE"
sub_repo sub_b "$(mkinner sub_inner_b "$SK_B")"; runscan "$ROOT/sub_b" --staged
report "submodule の中身(secret) (語なし)" pass "$V" "$GATE"
# checkout されていない gitlink(dir が無い)は従来どおり名指しで未走査 → warn
newrepo sub_c; git update-index --add --cacheinfo "160000,$(git -C "$ROOT/sub_inner_a" rev-parse HEAD),sub"; git add .gitignore >/dev/null 2>&1
runscan "$ROOT/sub_c" --staged
report "未 checkout の gitlink は未走査で warn" "GATE: warn" "$GATE" "$(printf '%s\n' "$out" | grep -c 'UNSCANNED submodule') unscanned"

# ── 境界: 裁定で固定した片側の形 ──────────────────────────────────────────────
# HOMEPATH path-shape の 5 形は honest residual FN で knob ではない(decisions/2026-07-26-leak-homepath-path-shape.md)。
boundary "command 直結 cd/home/<名> は撃たない"   'cd/home/realuser/x'        doc.md pass
boundary "token 途中の -I/home/<名> は撃たない"   'word-I/home/realuser/x'    doc.md pass
boundary "marker 位置の -I/home/<名> は撃たない"  '-I/home/realuser/x'        doc.md pass  # leak-ok: 合成 HOMEPATH 検体(行頭では撃たず、行内の引用符直後では撃つ)
boundary "path 続き文字で始まる行は撃たない"     '.../home/realuser/x'       doc.md pass
boundary "glob */home/<名> は撃たない"            '*/home/realuser/x'         doc.md pass
# 撃つ側に倒した形(静かな見逃しより騒がしい誤爆。SKILL.md「既知の穴と境界」)。
boundary "<placeholder> 直後の tail は撃つ"       '<world>/home/realuser/x'   doc.md fail  # leak-ok: 合成 HOMEPATH 検体
boundary "根に直結した - は撃つ"                  'echo "-/home/realuser/x"'  doc.md fail  # leak-ok: 合成 HOMEPATH 検体
boundary "未知の記号は fail 側"                   '!/home/realuser/x'         doc.md fail  # leak-ok: 合成 HOMEPATH 検体
# leak-ok は行全体・全検出器を抑制する(同じ行の本物も黙る)。行単位の印である限りこの形。
boundary "leak-ok は行全体を抑制する"            'key = "sk-0123456789abcdefghij"  # leak-ok' conf.py pass
# 引用符/backtick に直接包まれた leak-ok は印ではなく言及 ── 抑制せず全検出器に通す。
# 以前は `SUPPRESS in line` が全てだったので、規則そのものを書いた文 ──「hit は直す、
# leak-ok で抑制しない」── がその行の検出器を全部黙らせた。印を名指しする文書ほど
# 確実に gate が外れる形で、しかも [STALE-SUPPRESSION] 側が引用符内を除外していたので
# 「何も抑制していない抑制」としても報告されなかった。実測 2026-10-01、4 repo の印 208 行の
# うち 55 行が言及だけ、ivy は数えられた抑制 4 件中 3 件がそれだった。
boundary "backtick 内の言及は抑制しない"         'never suppress with `leak-ok`: key = "sk-0123456789abcdefghij"' conf.py fail  # leak-ok: 合成 SECRET 検体
boundary "二重引用符内の言及は抑制しない"        'SUPPRESS = "leak-ok" and key = "sk-0123456789abcdefghij"' conf.py fail  # leak-ok: 合成 SECRET 検体
boundary "言及と印が同居したら印が勝つ"          'cites `leak-ok` then marks: key = "sk-0123456789abcdefghij"  # leak-ok' conf.py pass

# 末尾の省略記号 = 表示のために切った値。内部の点は依然として撃つ。
boundary "末尾 ... の値は省略で秘密でない"       'authorization": "Bearer eyJ..."' note.md pass
boundary "末尾 … (全角) も省略"                 'authorization": "Bearer eyJ…"' note.md pass
boundary "点が値の内部なら撃つ"                 'authorization: "Bearer eyJhbGciOi...OiJKV1Qxyz"' note.md fail  # leak-ok: 合成 SECRET 検体
boundary "省略なしの値は撃つ"                   'authorization: "Bearer eyJhbGciOiJKV1QiLCJhbGc"' note.md fail  # leak-ok: 合成 SECRET 検体

echo ""
echo "OK $pass / MISS $fail / GAP $gap"
[ "$closed" = 0 ] || echo "CLOSED $closed ── 閉じた穴の cell を pair へ昇格し、SKILL.md と TODO を更新する"
[ "$fail" = 0 ] && [ "$closed" = 0 ] || exit 1
