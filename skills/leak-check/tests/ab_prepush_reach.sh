#!/bin/sh
# pre-push が「push で上がる blob を全部、上がる名前の全部で読むか」の計器(t-ah-20261014-163314)。
# ab_prepush.sh は語の有無で gate の結末を見る。ここは走査集合そのものを、hook と独立な oracle
# (範囲内の各 commit の tree を ls-tree -r で読み、remote 側から到達する blob を引いた集合)と
# 突き合わせる。scanner は stub に差し替え、hook が --records-from に渡した record をそのまま拾う。
#
# 2 段で見る。
#   oid 集合: 範囲内の commit から到達する新しい blob が、途中で消した file の分も含めて全部 record に在るか
#   (path, oid) 組: 同じ blob が範囲内で別の名前でも上がる時、その名前も record に在るか ──
#     scanner は名前で扱いを変える(.pdf 等は中身を読まず DATAFILE の warn)ので、rev-list が
#     blob ごとに1つだけ付ける名前が data 拡張子だと、別名の text として上がる中身が一度も読まれない。
# 後半は実 scanner で同じ形を回し、その穴が gate の結末(warn で通る / fail で止まる)に出るかを見る。

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REAL_HOOK="$HERE/../hooks/pre-push"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'
BOGUS='0000000000000000000000000000000000000001'
ZERO='0000000000000000000000000000000000000000'

rm -rf "$ROOT"; mkdir -p "$ROOT"
pass=0; fail=0
report() { # name expected actual detail
  if [ "$2" = "$3" ]; then pass=$((pass+1)); mark="OK  "; else fail=$((fail+1)); mark="MISS"; fi
  printf '%s  %-40s 期待=%-6s 実際=%-6s | %s\n' "$mark" "$1" "$2" "$3" "$4"
}

# stub: hook の解決順の先頭($here/leak_scan.sh)に置く。--records-from の文字列を含まないと
# hook は「古い scanner」として止まるので、それを含む。受けた record file を写して exit 0。
STUB="$ROOT/stub"; mkdir -p "$STUB/hooks"
cp "$REAL_HOOK" "$STUB/hooks/pre-push"
cat > "$STUB/leak_scan.sh" <<'EOF'
#!/bin/sh
# stub scanner: --records-from <f> を $LEAK_STUB_OUT へ写す
[ "$1" = --records-from ] && cp "$2" "$LEAK_STUB_OUT"
echo 'GATE: pass'
EOF

g() { git -c user.email=a@example.invalid -c user.name=a -c core.hooksPath=/dev/null "$@"; }

# hook の record から blob の (path, oid) 組だけを「oid<TAB>path」で1行ずつ。message file は落とす。
records_pairs() { # repo local remote
  out="$ROOT/records.$$"
  ( cd "$1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$2" "$3" \
      | LEAK_STUB_OUT="$out" sh "$STUB/hooks/pre-push" origin "$1.git" >/dev/null 2>&1 )
  tr '\0' '\n' < "$out" | sed -n 's/^[0-7]\{6\} blob \([0-9a-f]*\)	\(.*\)$/\1	\2/p' | sort -u
  rm -f "$out"
}
# oracle: 範囲の commit それぞれの tree を全部読み、除外側の commit 全部の tree にある blob を引く。
# hook の実装(rev-list --objects の差・log --raw)とは別の手段で数える。
oracle_pairs() { # repo range-args... ; 除外側は ORACLE_EXCL(空なら何も引かない)
  repo="$1"; shift
  ( cd "$repo" || exit 1
    : > "$ROOT/excl.$$"
    if [ -n "$ORACLE_EXCL" ]; then
      # shellcheck disable=SC2086
      for c in $(git rev-list $ORACLE_EXCL); do
        git ls-tree -r "$c" | awk '$2 == "blob" { print $3 }'
      done | sort -u > "$ROOT/excl.$$"
    fi
    for c in $(git rev-list "$@"); do
      git -c core.quotePath=false ls-tree -r "$c" | awk -F '\t' '{ split($1, m, " "); if (m[2] == "blob") print m[3] "\t" $2 }'
    # 除外側が空の時に NR==FNR は stdin 側を全部「除外側」と読む ── FILENAME で見分ける。
    done | sort -u | awk -F '\t' 'FILENAME == ARGV[1] { x[$1] = 1; next } !($1 in x)' "$ROOT/excl.$$" -
    rm -f "$ROOT/excl.$$" )
}

# 検体: remote tip(c0)の後に、追加して消した file・merge でだけ生まれる blob・data 拡張子への
# rename(同じ oid)・公開済みの中身へ戻した file を含む履歴。
R="$ROOT/reach"; mkdir -p "$R"; cd "$R" || exit 1
g init -q -b main .
printf 'base\n' > base.md; printf 'keep v0\n' > keep.md; printf 'old\n' > revert.md
g add .; g commit -qm c0; C0="$(git rev-parse HEAD)"
git update-ref refs/remotes/origin/main "$C0"
printf 'deleted later\n' > gone.md; printf 'renamed later\n' > moved.md; printf 'new\n' > revert.md
g add .; g commit -qm c1
g checkout -q -b side
printf 'side\n' > side.md; printf 'keep side\n' > keep.md; g add .; g commit -qm side
g checkout -q main
printf 'keep main\n' > keep.md; g add .; g commit -qm main-edit
g merge -q side -m merge >/dev/null 2>&1
printf 'keep merged only\n' > keep.md; g add keep.md; g commit -q --no-edit
g rm -q gone.md; g mv moved.md moved.pdf; printf 'old\n' > revert.md
g add .; g commit -qm c4
TIP="$(git rev-parse HEAD)"
cd - >/dev/null || exit 1

echo "=== leak-check pre-push 到達集合 ==="

# 経路1: remote tip が手元にある(fast-forward の push。origin/main..main がこれ)
ORACLE_EXCL="$C0" oracle_pairs "$R" "$C0..$TIP" > "$ROOT/oracle1"
records_pairs "$R" "$TIP" "$C0" > "$ROOT/hook1"
cut -f1 "$ROOT/oracle1" | sort -u > "$ROOT/oracle1.oid"; cut -f1 "$ROOT/hook1" | sort -u > "$ROOT/hook1.oid"
grep -q '	gone.md$' "$ROOT/oracle1" && has=有 || has=無
report "検体: 範囲に消した file(gone.md)が在る" 有 "$has" "oracle $(wc -l < "$ROOT/oracle1" | tr -d ' ') 組"
miss="$(comm -23 "$ROOT/oracle1.oid" "$ROOT/hook1.oid" | wc -l | tr -d ' ')"
extra="$(comm -13 "$ROOT/oracle1.oid" "$ROOT/hook1.oid" | wc -l | tr -d ' ')"
report "1 差分経路: 新しい blob の oid 全部" "0/0" "$miss/$extra" "不足/余分(oracle $(wc -l < "$ROOT/oracle1.oid" | tr -d ' ') oid)"
miss="$(comm -23 "$ROOT/oracle1" "$ROOT/hook1" | wc -l | tr -d ' ')"
extra="$(comm -13 "$ROOT/oracle1" "$ROOT/hook1" | wc -l | tr -d ' ')"
report "1 差分経路: (path, oid) 組全部" "0/0" "$miss/$extra" "不足/余分 $(comm -23 "$ROOT/oracle1" "$ROOT/hook1" | cut -f2 | tr '\n' ' ')"

# 経路2: remote tip が手元に無い(全数)
ORACLE_EXCL="" oracle_pairs "$R" "$TIP" > "$ROOT/oracle2"
records_pairs "$R" "$TIP" "$BOGUS" > "$ROOT/hook2"
miss="$(comm -23 "$ROOT/oracle2" "$ROOT/hook2" | wc -l | tr -d ' ')"
extra="$(comm -13 "$ROOT/oracle2" "$ROOT/hook2" | wc -l | tr -d ' ')"
report "2 全数経路: (path, oid) 組全部" "0/0" "$miss/$extra" "不足/余分 $(comm -23 "$ROOT/oracle2" "$ROOT/hook2" | cut -f2 | tr '\n' ' ')"

# 経路3: 新規 branch(remote sha 全 0、push 先 namespace の origin/main が公開点)
ORACLE_EXCL="$C0" oracle_pairs "$R" "$TIP" --not "$C0" > "$ROOT/oracle3"
records_pairs "$R" "$TIP" "$ZERO" > "$ROOT/hook3"
miss="$(comm -23 "$ROOT/oracle3" "$ROOT/hook3" | wc -l | tr -d ' ')"
extra="$(comm -13 "$ROOT/oracle3" "$ROOT/hook3" | wc -l | tr -d ' ')"
report "3 新規branch経路: (path, oid) 組全部" "0/0" "$miss/$extra" "不足/余分 $(comm -23 "$ROOT/oracle3" "$ROOT/hook3" | cut -f2 | tr '\n' ' ')"

# --- 実 scanner: 語を含む notes.md を後の commit で notes.pdf に rename(中身は同じ blob)。
# 中身は notes.md として push で上がる。gate は語で止まらなければならない。
build_rename() { # dir
  mkdir -p "$1"; cd "$1" || exit 1
  g init -q -b main .
  printf '%s\n' "$TERM_A" > .leak-denylist; printf '.leak-denylist\n' > .gitignore
  printf '# doc\n' > base.md; g add base.md .gitignore; g commit -qm base
  BASE="$(git rev-parse HEAD)"
  printf '顧客: %s との契約について\n' "$TERM_A" > notes.md; g add notes.md; g commit -qm notes
  g mv notes.md notes.pdf; g commit -qm 'to pdf'
  TIP="$(git rev-parse HEAD)"
  cd - >/dev/null || exit 1
}
run_real() { # repo local remote
  out="$(cd "$1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$2" "$3" \
          | LEAK_CHECK_VERBOSE=1 sh "$REAL_HOOK" origin "$1.git" 2>&1)"
  RC=$?
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  printf '\n########## %s (local=%s remote=%s)\n%s\n' "$1" "$2" "$3" "$out" >> "$ROOT/hook.log"
}
verdict() { [ "$RC" = 0 ] && echo pass || echo fail; }

build_rename "$ROOT/ren1"
run_real "$ROOT/ren1" "$TIP" "$BASE"
report "4A 差分経路: 別名 .pdf の中身を .md で読む" fail "$(verdict)" "$GATE"
build_rename "$ROOT/ren2"
run_real "$ROOT/ren2" "$TIP" "$BOGUS"
report "4B 全数経路: 同上" fail "$(verdict)" "$GATE"
build_rename "$ROOT/ren3"
( cd "$ROOT/ren3" && git update-ref refs/remotes/origin/main "$BASE" )
run_real "$ROOT/ren3" "$TIP" "$ZERO"
report "4C 新規branch経路: 同上" fail "$(verdict)" "$GATE"

echo ""
echo "OK $pass / MISS $fail / GAP 0"
[ "$fail" = 0 ] || exit 1
