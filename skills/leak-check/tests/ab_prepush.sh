#!/bin/sh
# leak-check pre-push hook の A/B 対照。
# 各形について「語が入っている検体 A」と「語が無いだけで他は同一の検体 B」を作り、
# A で fail・B で pass することを確かめる。片側だけの clean は無検査と区別がつかない。
# fail した時は本文走査件数も見る ── 0 件の fail は検出ではない。

set -u
HOOK="$(cd "$(dirname "$0")/../hooks" && pwd)/pre-push"
ROOT="${TMPDIR:-/tmp}/ab-$(basename "$0" .sh)"
TERM_A='ゼツエイ商事株式会社'
BOGUS='0000000000000000000000000000000000000001'   # 存在しない remote tip(force-push を模す)

rm -rf "$ROOT"; mkdir -p "$ROOT"
pass=0; fail=0

# 1レコード = 期待 / 実際 / 走査量
report() { # name expected actual gate scanset
  if [ "$2" = "$3" ]; then pass=$((pass+1)); mark="OK  "; else fail=$((fail+1)); mark="MISS"; fi
  printf '%s  %-34s 期待=%-4s 実際=%-4s | %s | %s\n' "$mark" "$1" "$2" "$3" "$4" "$5"
}

run_hook() { # repo local_sha remote_sha -> sets RC GATE SCANSET
  out="$(cd "$1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$2" "$3" | sh "$HOOK" 2>&1)"
  RC=$?
  printf '\n########## %s (local=%s remote=%s)\n%s\n' "$1" "$2" "$3" "$out" >> "$ROOT/hook.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  SCANSET="$(printf '%s\n' "$out" | grep -o '\[SCAN-SET\].*' | tail -1)"
  [ -z "$GATE" ] && GATE="GATE:なし"
  [ -z "$SCANSET" ] && SCANSET="[SCAN-SET]なし"
  LAST_OUT="$out"
}

verdict() { [ "$RC" = 0 ] && echo pass || echo fail; }

# 検体を1つ作る。$1=名前 $2=語(空なら B 検体) $3=形
build() {
  name="$1"; word="$2"; shape="$3"
  r="$ROOT/$name"; mkdir -p "$r"; cd "$r" || exit 1
  git init -q . >/dev/null 2>&1
  # 検体の中には語が入る。global の leak-check pre-commit hook が働くと commit 自体が
  # 止まり、検体が組み上がらないまま「A/B を回した」ことになる ── 検体作りでは hook を切る。
  git config core.hooksPath /dev/null
  printf '%s\n' "$TERM_A" > .leak-denylist          # repo スコープ(untracked のまま)
  printf '.leak-denylist\n' > .gitignore
  body="${word:-取引先}"
  git config user.email a@example.invalid; git config user.name a

  case "$shape" in
    blob-tip)      # 差分経路: tip の blob に入る
      printf '# doc\n' > base.md
      git add base.md .gitignore; git commit -qm base
      BASE="$(git rev-parse HEAD)"
      printf '顧客: %s との契約について\n' "$body" > doc.md
      git add doc.md; git commit -qm 'add doc'
      ;;
    blob-history)  # 全数経路: 中間 commit にだけ入り、tip では消えている
      printf '# doc\n' > base.md
      git add base.md .gitignore; git commit -qm base
      BASE="$(git rev-parse HEAD)"
      printf '顧客: %s との契約について\n' "$body" > secret.md
      git add secret.md; git commit -qm 'add'
      git rm -q secret.md; git commit -qm 'remove'
      ;;
    message)       # commit message にだけ入る(blob には一切無い)
      printf '# doc\n' > base.md
      git add base.md .gitignore; git commit -qm base
      BASE="$(git rev-parse HEAD)"
      printf 'x\n' >> base.md
      git add base.md
      git commit -qm "PII を除去した(対象: $body)"
      ;;
    author)        # author 行にだけ入る
      printf '# doc\n' > base.md
      git add base.md .gitignore; git commit -qm base
      BASE="$(git rev-parse HEAD)"
      printf 'x\n' >> base.md
      git add base.md
      git -c user.name="$body" -c user.email=a@example.invalid commit -qm 'edit'
      ;;
  esac
  TIP="$(git rev-parse HEAD)"
  # 検体の自己確認: A 検体には語が本当に入っているか、B 検体には本当に無いかを、
  # 検査器と独立に(全 object の中身 + commit object)確かめる。これが無いと、
  # 「A が pass した」が「検出器が見落とした」なのか「検体に語が無かった」なのか分からない。
  dump="$r/.fixture-dump"
  { git rev-list --objects --all | awk '{print $1}' | git cat-file --batch
    git log --all --format='%an <%ae>%n%B'; } > "$dump" 2>/dev/null
  FIXBYTES="$(wc -c < "$dump" | tr -d ' ')"
  # -a が要る。dump には tree object の生バイトが混ざり、語がその行に載ると
  # 素の grep はその行を落として「一致なし」を返す(実測: 素=0 / -a=1)。
  if LC_ALL=C grep -qaF "$TERM_A" "$dump"; then FIXHAS=有; else FIXHAS=無; fi
  want_has=有; [ -z "$word" ] && want_has=無
  if [ "$FIXHAS" != "$want_has" ] || [ "$FIXBYTES" -lt 100 ]; then
    printf 'FIXTURE-BROKEN  %-14s 語=%s(期待 %s) dump=%s bytes\n' "$name" "$FIXHAS" "$want_has" "$FIXBYTES"
    fail=$((fail+1))
  fi
  cd - >/dev/null || exit 1
}

echo "=== leak-check pre-push A/B ==="
echo "検体語: $TERM_A(repo スコープ denylist に登録)"
echo ""

# --- 形1: 差分経路(remote tip が手元にある)
build k1a "$TERM_A" blob-tip;  A_REPO="$ROOT/k1a"; A_BASE="$BASE"; A_TIP="$TIP"
run_hook "$A_REPO" "$A_TIP" "$A_BASE"; report "1A 差分・語あり" fail "$(verdict)" "$GATE" "$SCANSET"
build k1b "" blob-tip;         B_REPO="$ROOT/k1b"
run_hook "$B_REPO" "$TIP" "$BASE"; report "1B 差分・語なし" pass "$(verdict)" "$GATE" "$SCANSET"

# --- 形2: 全数経路(remote tip が手元に無い = 履歴書換の force-push)
build k2a "$TERM_A" blob-history
run_hook "$ROOT/k2a" "$TIP" "$BOGUS"; report "2A 全数・履歴の blob に語" fail "$(verdict)" "$GATE" "$SCANSET"
build k2b "" blob-history
run_hook "$ROOT/k2b" "$TIP" "$BOGUS"; report "2B 全数・語なし" pass "$(verdict)" "$GATE" "$SCANSET"

# --- 形2': 同じ検体を差分経路で見ても撃つ(2026-07-30 に閉じた)。
# tip 同士の差分は、中間 commit で足して tip までに消した blob を列挙 0 件にする。その blob は
# push で上がるので、列挙 0 件の pass は「押す物が無い」ではなく「見ていない」だった。
build k2c "$TERM_A" blob-history
run_hook "$ROOT/k2c" "$TIP" "$BASE"; report "2C 差分経路でも履歴の blob を見る" fail "$(verdict)" "$GATE" "$SCANSET"
# 差分経路で message と author を見るか(全数経路にしかセルが無く、通常経路は盲だった)
build k3c "$TERM_A" message
run_hook "$ROOT/k3c" "$TIP" "$BASE"; report "3C 差分経路・message に語" fail "$(verdict)" "$GATE" "$SCANSET"
build k4c "$TERM_A" author
run_hook "$ROOT/k4c" "$TIP" "$BASE"; report "4C 差分経路・author に語" fail "$(verdict)" "$GATE" "$SCANSET"

# --- 形3: commit message
build k3a "$TERM_A" message
run_hook "$ROOT/k3a" "$TIP" "$BOGUS"; report "3A 全数・message に語" fail "$(verdict)" "$GATE" "$SCANSET"
build k3b "" message
run_hook "$ROOT/k3b" "$TIP" "$BOGUS"; report "3B 全数・語なし" pass "$(verdict)" "$GATE" "$SCANSET"

# --- 形4: author 行
build k4a "$TERM_A" author
run_hook "$ROOT/k4a" "$TIP" "$BOGUS"; report "4A 全数・author に語" fail "$(verdict)" "$GATE" "$SCANSET"
build k4b "" author
run_hook "$ROOT/k4b" "$TIP" "$BOGUS"; report "4B 全数・語なし" pass "$(verdict)" "$GATE" "$SCANSET"

# --- 形5: 新規 branch(remote sha が全 0)
build k5a "$TERM_A" blob-tip
run_hook "$ROOT/k5a" "$TIP" "0000000000000000000000000000000000000000"; report "5A 新規branch・語あり" fail "$(verdict)" "$GATE" "$SCANSET"
build k5b "" blob-tip
run_hook "$ROOT/k5b" "$TIP" "0000000000000000000000000000000000000000"; report "5B 新規branch・語なし" pass "$(verdict)" "$GATE" "$SCANSET"

echo ""
echo "OK $pass / MISS $fail"
[ "$fail" = 0 ] || exit 1
