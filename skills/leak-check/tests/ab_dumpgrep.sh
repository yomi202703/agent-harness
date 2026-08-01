#!/bin/sh
# object dump を grep で検査する手順そのものを A/B にかける。pre-push の全数走査
# (remote の tip が手元に無い時)が同じ形を踏む。
# dump には tree object の生バイトが混ざる。grep がこれをバイナリと見なすと、
# 語が在っても「一致なし」を返す ── 在る検体を見つけられない検証手順は無検査と同じ。
# grep の実装ごとに外れ方が違うので、実装 x flag の全組合せで測る。
set -u
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'      # 在る語(陽性)
TERM_N='ZZQQXX不在語'              # 在らない語(陰性)
rm -rf "$ROOT"; mkdir -p "$ROOT"
pass=0; fail=0
report() {
  if [ "$2" = "$3" ]; then pass=$((pass+1)); m="OK  "; else fail=$((fail+1)); m="MISS"; fi
  printf '%s  %-46s 期待=%-7s 実際=%s\n' "$m" "$1" "$2" "$3"
}

r="$ROOT/repo"; mkdir -p "$r"; cd "$r" || exit 1
git init -q .; git config core.hooksPath /dev/null
git config user.email a@example.invalid; git config user.name a
printf '# doc\n' > base.md; git add base.md; git commit -qm base
printf '顧客: %s との契約\n' "$TERM_A" > doc.md; git add doc.md; git commit -qm add

# 手順書どおりに dump を作る
git rev-list --all --objects | awk '{print $1}' | git cat-file --batch > "$ROOT/dump"
echo "dump: $(wc -c < "$ROOT/dump" | tr -d ' ') bytes / NUL $(LC_ALL=C tr -dc '\000' < "$ROOT/dump" | wc -c | tr -d ' ') 個"
echo ""

# 判定は exit status で。件数だけ見ると「0 と出た」と「何も出さずに終わった」が
# 同じ空文字に見え、無検査を clean と読み違える。
hit() { # grep_path locale flags term
  env $2 "$1" $3 "$4" "$ROOT/dump" >/dev/null 2>&1 && echo 見つかる || echo 見逃す
}

BSD=/usr/bin/grep
# agent の shell の grep は ugrep へ差し替えられ、-I(バイナリ file を読まない)が
# 常に付く。sh からは見えないので、最新の shell snapshot を読む shim で再現する。
# snapshot が無い環境ではこの列を飛ばす ── 再現できない物を「試して通った」と数えない。
WRAP=""
snap="$(ls -t "$HOME"/.claude/shell-snapshots/snapshot-zsh-*.sh 2>/dev/null | head -1)"
if [ -n "$snap" ] && [ -x /bin/zsh ]; then
  printf '#!/bin/zsh\nsource %s >/dev/null 2>&1\ngrep "$@"\n' "$snap" > "$ROOT/wrapgrep"
  chmod +x "$ROOT/wrapgrep"; WRAP="$ROOT/wrapgrep"
else
  echo "(shell snapshot 不在 ── agent shell の grep 列は飛ばす)"
fi

for g in "$BSD" $WRAP; do
  n="$(basename "$g")"
  report "$n 旧形(locale 既定・-a なし)"  "見逃す"   "$(hit "$g" "" "-cF" "$TERM_A")"
  printf "観測  %-46s -> %s\n" "$n LC_ALL=C だけ" "$(hit "$g" "LC_ALL=C" "-cF" "$TERM_A")"
  printf "観測  %-46s -> %s\n" "$n -a だけ" "$(hit "$g" "" "-acF" "$TERM_A")"
  report "$n 新形(LC_ALL=C + -a)"        "見つかる" "$(hit "$g" "LC_ALL=C" "-acF" "$TERM_A")"
  report "$n 新形・陰性対照"               "見逃す"   "$(hit "$g" "LC_ALL=C" "-acF" "$TERM_N")"
done

echo ""
echo "OK $pass / MISS $fail  (「観測」行は環境差を並べるだけで判定しない)"
