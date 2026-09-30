#!/bin/sh
# leak-check pre-push hook の A/B 対照。
# 各形について「語が入っている検体 A」と「語が無いだけで他は同一の検体 B」を作り、
# A で fail・B で pass することを確かめる。片側だけの clean は無検査と区別がつかない。
# fail した時は本文走査件数も見る ── 0 件の fail は検出ではない。

set -u
# B 側の pass でも [SCAN-SET] と GATE 行を読むので、hook に pass の出力を捨てさせない。
export LEAK_CHECK_VERBOSE=1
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

run_hook() { # repo local_sha remote_sha -> sets RC GATE SCANSET(push 先は origin ── git が常に渡す 2 引数)
  out="$(cd "$1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$2" "$3" | sh "$HOOK" origin "$1.git" 2>&1)"
  RC=$?
  printf '\n########## %s (local=%s remote=%s)\n%s\n' "$1" "$2" "$3" "$out" >> "$ROOT/hook.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  SCANSET="$(printf '%s\n' "$out" | grep -o '\[SCAN-SET\].*' | tail -1)"
  [ -z "$GATE" ] && GATE="GATE:なし"
  [ -z "$SCANSET" ] && SCANSET="[SCAN-SET]なし"
  LAST_OUT="$out"
}

verdict() { [ "$RC" = 0 ] && echo pass || echo fail; }

# push 先 remote を名指しして hook を呼ぶ(git は $1=remote 名 $2=url で渡す)。
run_hook_to() { # repo local_sha remote_sha remote_name remote_url
  out="$(cd "$1" && printf 'refs/heads/main %s refs/heads/main %s\n' "$2" "$3" | sh "$HOOK" "$4" "$5" 2>&1)"
  RC=$?
  printf '\n########## %s (local=%s remote=%s to=%s)\n%s\n' "$1" "$2" "$3" "$4" "$out" >> "$ROOT/hook.log"
  GATE="$(printf '%s\n' "$out" | grep -o 'GATE: [a-z]*' | tail -1)"
  SCANSET="$(printf '%s\n' "$out" | grep -o '\[SCAN-SET\].*' | tail -1)"
  [ -z "$GATE" ] && GATE="GATE:なし"
  [ -z "$SCANSET" ] && SCANSET="[SCAN-SET]なし"
  LAST_OUT="$out"
}
# 既知の穴は GAP cell で持つ: 理想の結末と今の結末を並べ、今のままなら GAP、理想に届けば CLOSED
# (赤 ── その commit で通常の cell へ昇格する)。ab_detectors.sh と同じ勘定。
gap=0; closed=0
gap_report() { # label ideal actual gate scanset
  if [ "$3" = "$2" ]; then closed=$((closed+1)); m="CLOSED"; else gap=$((gap+1)); m="GAP   "; fi
  printf '%s %-32s 理想=%-4s 実際=%-4s | %s | %s\n' "$m" "$1" "$2" "$3" "$4" "$5"
}

# 走査範囲そのものを直接見るための計器。gate の pass/fail だけでは「範囲が正しく縮んだ」と
# 「検出器が見落とした」が同じ pass に見える ── 列挙件数を期待値と突き合わせて範囲を固定する。
count_report() { # name expected_count
  actual="$(printf '%s\n' "$SCANSET" | sed -n 's/.*列挙 \([0-9][0-9]*\) 件.*/\1/p')"
  [ -z "$actual" ] && actual=なし
  if [ "$2" = "$actual" ]; then pass=$((pass+1)); mark="OK  "; else fail=$((fail+1)); mark="MISS"; fi
  printf '%s  %-34s 期待=%-4s 実際=%-4s | %s | %s\n' "$mark" "$1" "列挙$2" "列挙$actual" "$GATE" "$SCANSET"
}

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
    newbranch-published|newbranch-own|newbranch-nobase)
      # 新規 branch 経路(remote sha が全 0)。「既に公開済みの履歴」と「branch 自身の commit」を
      # 分けて置く。この3形では語の置き場所を shape が決めるので $word は使わない ── 呼び出し側は
      # 常に語ありで呼び、検体の自己確認(語が object graph に本当に入っているか)はそのまま効く。
      printf '# doc\n' > base.md
      git add base.md .gitignore; git commit -qm base
      pub=取引先; own=取引先
      case "$shape" in
        newbranch-own) own="$TERM_A" ;;
        *)             pub="$TERM_A" ;;
      esac
      printf '顧客: %s との契約について\n' "$pub" > published.md
      git add published.md; git commit -qm 'published'
      BASE="$(git rev-parse HEAD)"
      if [ "$shape" != newbranch-nobase ]; then
        # 実際の公開点。ここより手前を引くと、既に remote にある commit を検査して誤 block する。
        git update-ref refs/remotes/origin/main "$BASE"
        # refname 順で先頭に来る、公開点より手前を指す無関係な tracking ref(削除した remote の残骸)。
        # 旧実装の `for-each-ref refs/remotes | head -1` が掴んでいたのはこれ。
        git update-ref refs/remotes/aaa-removed/old "$(git rev-parse HEAD^)"
      fi
      printf '顧客: %s との打合せ\n' "$own" > work.md
      git add work.md; git commit -qm 'branch work'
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

# --- 形6: 新規 branch の基準の取り方(refname 順の先頭を掴んでいた欠陥を固定する)
# tracking ref が複数あり、refname 順の先頭が公開点より手前の無関係な ref である形。旧実装は
# それを基準にし、merge-base が公開点のはるか手前へ落ちて、既に remote にある commit まで
# 走査していた(firstmate repo で実測 68 commit・公開済みの author 行で新規 branch の push が全滅)。
ZERO=0000000000000000000000000000000000000000
build k6a "$TERM_A" newbranch-published
run_hook "$ROOT/k6a" "$TIP" "$ZERO"; report "6A 新規branch・語は公開済み側だけ" pass "$(verdict)" "$GATE" "$SCANSET"
# 範囲そのものを固定する。branch 自身の commit の blob 1つ + commit message ファイル 1つ = 2。
# 旧実装の範囲だと公開済みの published.md が混ざって 3 になる。
count_report "6A 範囲は branch 自身の commit だけ" 2

# 語が branch 自身の commit にあれば、範囲を縮めても当てる ── 縮めた範囲が検査を盲にしていない。
build k6b "$TERM_A" newbranch-own
run_hook "$ROOT/k6b" "$TIP" "$ZERO"; report "6B 新規branch・語は自分の commit" fail "$(verdict)" "$GATE" "$SCANSET"
count_report "6B 範囲は branch 自身の commit だけ" 2

# tracking ref が1本も無い = 基準が取れない。全数へ落ちる(語は公開済み側にあるが全数なので当たる)。
build k6c "$TERM_A" newbranch-nobase
run_hook "$ROOT/k6c" "$TIP" "$ZERO"; report "6C 新規branch・基準なしは全数" fail "$(verdict)" "$GATE" "$SCANSET"
count_report "6C 全数(base.md/.gitignore/published.md/work.md + message)" 5

# push 先 namespace の tracking ref の1本が壊れている(手で書いた残骸)。--glob 側で rev-list が 128 で
# 落ちるので、絞った範囲を捨てて全数へ落ちる ── 失敗時に広く引くことは絶対にしない、を固定する。
# 語は公開済み側にだけ在るので、範囲が絞れていれば pass する。fail するのは全数へ落ちた時だけ。
# (別 namespace の壊れた ref は 2026-09-20 から範囲に関係しない ── push 先だけを見るため。)
build k6d "$TERM_A" newbranch-published
mkdir -p "$ROOT/k6d/.git/refs/remotes/origin"
printf '%s\n' "$BOGUS" > "$ROOT/k6d/.git/refs/remotes/origin/broken"
run_hook "$ROOT/k6d" "$TIP" "$ZERO"; report "6D 壊れた tracking ref は全数へ落ちる" fail "$(verdict)" "$GATE" "$SCANSET"
count_report "6D 全数(公開済みの blob も含む)" 5
# 劣化を黙って飲まないことも固定する。全数へ落ちたことは件数で見えるが、原因が operator に届くかは
# 別 ── 壊れた ref が1本あるだけで絞り込みは恒久的に効かなくなり、遅さと誤 block しか見えなくなる。
if printf '%s\n' "$LAST_OUT" | grep -q 'remote-tracking ref を含む列挙に失敗'; then NOTE=有; else NOTE=無; fi
report "6D 劣化を stderr で告げる" 有 "$NOTE" "$GATE" "$SCANSET"

# --- 形7: 「公開済み」は push 先 remote の namespace で判定する(2026-09-20 に閉じた。d-ah-20260919-017)
# 語は origin(private)へ押した履歴にだけ在り、今回の push 先は別 remote。その remote にとって語は
# 初出なので fail。公開済みと分かっている remote は leak-check.publicRemote で宣言すると差し引かれる。
build k7 "$TERM_A" newbranch-published
run_hook_to "$ROOT/k7" "$TIP" "$ZERO" public "$ROOT/k7-public.git"
report "7A 別 remote への初回 push は初出" fail "$(verdict)" "$GATE" "$SCANSET"
count_report "7A 初回 push は全数" 5
( cd "$ROOT/k7" && git config --add leak-check.publicRemote origin )
run_hook_to "$ROOT/k7" "$TIP" "$ZERO" public "$ROOT/k7-public.git"
report "7B 宣言した公開 remote は差し引く" pass "$(verdict)" "$GATE" "$SCANSET"
count_report "7B 範囲は branch 自身の commit だけ" 2
# namespace は remote.<name>.fetch の dst 側から解く ── remote 名と namespace が一致しない repo。
build k7c "$TERM_A" newbranch-published
( cd "$ROOT/k7c" && git update-ref refs/remotes/mirror-ns/main "$BASE" && git update-ref -d refs/remotes/origin/main \
  && git config remote.upstream.url "$ROOT/k7c-up.git" && git config remote.upstream.fetch '+refs/heads/*:refs/remotes/mirror-ns/*' )
run_hook_to "$ROOT/k7c" "$TIP" "$ZERO" upstream "$ROOT/k7c-up.git"
report "7C namespace は fetch refspec の dst" pass "$(verdict)" "$GATE" "$SCANSET"
count_report "7C 範囲は branch 自身の commit だけ" 2

echo ""
echo "OK $pass / MISS $fail / GAP $gap"
[ "$closed" = 0 ] || echo "CLOSED $closed ── 閉じた穴の cell を通常の cell へ昇格し、SKILL.md と TODO を更新する"
[ "$fail" = 0 ] && [ "$closed" = 0 ] || exit 1
