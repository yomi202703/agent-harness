#!/bin/sh
# bug-hunt 回収の PoC オラクル gate。usage: sh scripts/repro_gate.sh <worktree> <poc_path> <run_cmd> [base_ref]
#
# 芯: worker が主張したバグが「未改変の元コードで実際に再現するか」を機械で確かめる ──
# worker がソースを編集して自作したバグを「発見」と偽るのを止める最後のオラクル(Cloudflare 方式)。
# triage_gate.sh(repo の green gate = 回帰)とは別物・両者 AND で回収可否を判断する。
#
# 引数:
#   worktree  worker の隔離 worktree(fix と PoC がここにある)
#   poc_path  worktree 相対の PoC 成果物(ファイル or ディレクトリ)── base checkout に重ねる対象
#   run_cmd   PoC の実行コマンド(cwd = checkout で sh -c 実行)
#             規約: バグが在る時に非0で終わる(バグを検知する test)・バグが無ければ0
#   base_ref  未改変の base(既定 = ivy が焼く branch.<cur>.base・無ければ明示必須)
#
# 判定(GATE: を1行・exit code で機械が拾える):
#   GATE: pass (fix-confirmed)   base で再現(非0)かつ worktree HEAD で解消(0)── fail→pass flip     exit 0
#   GATE: pass (repro-only)      base で再現(非0)だが HEAD でも未修正(非0)── 実在の報告のみ知見     exit 0
#   GATE: fail (not-reproduced)  base で再現しない(0)── 自作/幻覚の疑い・回収しない              exit 1
#   GATE: error                  base 解決/PoC 不在/worktree 生成の失敗                            exit 2

wt="$1"; poc="$2"; run="$3"; base="$4"

if [ -z "$wt" ] || [ ! -d "$wt" ] || [ -z "$poc" ] || [ -z "$run" ]; then
  echo "usage: sh scripts/repro_gate.sh <worktree> <poc_path> <run_cmd> [base_ref]" >&2
  exit 64
fi
if [ ! -e "$wt/$poc" ]; then
  echo "GATE: error (poc_path 不在: $poc)"; exit 2
fi

# base_ref 既定 = ivy が worktree 生成時に焼く branch.<branch>.base
if [ -z "$base" ]; then
  br="$(git -C "$wt" rev-parse --abbrev-ref HEAD 2>/dev/null)"
  base="$(git -C "$wt" config "branch.$br.base" 2>/dev/null)"
fi
if [ -z "$base" ] || ! git -C "$wt" rev-parse --verify --quiet "$base^{commit}" >/dev/null 2>&1; then
  echo "GATE: error (base_ref 未解決 ── 第4引数で明示するか branch.<b>.base を焼くこと)"; exit 2
fi

log="$(mktemp)"

# 1. worktree HEAD(fix があればここに)で PoC 実行
( cd "$wt" && sh -c "$run" ) >"$log" 2>&1
rc_head=$?
echo "[head $(git -C "$wt" rev-parse --short HEAD)] run rc=$rc_head" >>"$log"

# 2. 未改変 base の checkout を作り、PoC 成果物だけを重ねて実行
basewt="$(mktemp -d)/base"
if ! git -C "$wt" worktree add --detach "$basewt" "$base" >>"$log" 2>&1; then
  echo "GATE: error (base worktree 生成失敗)"; tail -n 20 "$log"; rm -f "$log"; exit 2
fi
mkdir -p "$(dirname "$basewt/$poc")"
cp -R "$wt/$poc" "$basewt/$poc"
( cd "$basewt" && sh -c "$run" ) >>"$log" 2>&1
rc_base=$?
echo "[base $(git -C "$wt" rev-parse --short "$base")] run rc=$rc_base" >>"$log"

# 後片付け(worktree は元 repo 経由で外す・--force で PoC overlay ごと)
git -C "$wt" worktree remove --force "$basewt" >>"$log" 2>&1
rm -rf "$(dirname "$basewt")"

# 3. 判定 ── base で再現(非0)が real の必要条件
if [ "$rc_base" -eq 0 ]; then
  echo "GATE: fail (not-reproduced ── 未改変 base で PoC が再現しない・自作/幻覚の疑い)"
  tail -n 20 "$log"; rm -f "$log"; exit 1
fi
if [ "$rc_head" -eq 0 ]; then
  echo "GATE: pass (fix-confirmed ── base 再現→HEAD 解消の fail→pass flip)"
else
  echo "GATE: pass (repro-only ── base で実在再現・HEAD は未修正の報告のみ知見)"
fi
tail -n 20 "$log"; rm -f "$log"; exit 0
