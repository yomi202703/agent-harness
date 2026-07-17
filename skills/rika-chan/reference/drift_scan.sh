#!/bin/sh
# drift_scan.sh ── doc-code 協調ドリフトの候補生成(ripple-check の doc-code lens 用)。
# 変更集合(git scope)の中で、機構ファイル(スクリプト/コード)は変わったのに、それを説明する
# doc(*.md)が同じ集合に現れなかった対を候補として出す。global CLAUDE.md の
# 「機構更新=その機構を説明する doc も同じ commit で更新」規則の機械的な網。
# doc が機構を「説明している」の判定は「その doc が機構のパス or basename を参照している」で近似する。
# usage:
#   sh drift_scan.sh                 # scope = staged + working(未 commit の変更面)
#   sh drift_scan.sh --staged        # staged のみ
#   sh drift_scan.sh <range>         # 例: HEAD~3..HEAD / main..HEAD(commit 範囲)
#
# 出力は「候補」だけ。doc が本当に腐ったかは意図で割れる ── ripple-check の確信ゲートで、
# モデルが grep して読み、doc が旧前提を字面で述べている時だけ直す。ゲートではない(常に exit 0)。
# basename 参照は広めに拾う(共通名は過検出しうる)が、候補は人/モデルが場で捨てる前提。

set -u
mode="${1:-}"

# --- 変更集合(機構側は ACM = 追加/変更、削除は supersession の領分)---
if [ "$mode" = "--staged" ]; then
  changed="$(git diff --cached --name-only 2>/dev/null)"
  mech="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)"
elif [ -n "$mode" ] && printf '%s' "$mode" | grep -q '\.\.'; then
  changed="$(git diff --name-only "$mode" 2>/dev/null)"
  mech="$(git diff --name-only --diff-filter=ACM "$mode" 2>/dev/null)"
else
  # 既定: staged + working の合併
  changed="$(git diff --cached --name-only 2>/dev/null; git diff --name-only 2>/dev/null)"
  mech="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null; git diff --name-only --diff-filter=ACM 2>/dev/null)"
fi
if [ -z "$mech" ]; then
  echo "drift: 候補なし(機構ファイルの変更が scope に無い)"; exit 0
fi

PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "drift: python3/python 不在 ── skip"; exit 0; }

cf="$(mktemp)"; mf="$(mktemp)"
printf '%s\n' "$changed" | sort -u | sed '/^$/d' > "$cf"
printf '%s\n' "$mech"    | sort -u | sed '/^$/d' > "$mf"

"$PY" - "$cf" "$mf" <<'PY'
import os, re, subprocess, sys

changed = {l for l in open(sys.argv[1], encoding='utf-8').read().splitlines() if l.strip()}
mech_all = [l for l in open(sys.argv[2], encoding='utf-8').read().splitlines() if l.strip()]

# 機構 = コード/スクリプト拡張子。doc = .md。doc は機構でない。
MECH_EXT = ('.py', '.sh', '.js', '.ts', '.tsx', '.jsx', '.mjs', '.cjs',
            '.rs', '.go', '.rb', '.mm', '.c', '.h', '.cpp', '.java', '.lua', '.ps1')
def is_mech(p): return p.endswith(MECH_EXT)

changed_docs = {p for p in changed if p.endswith('.md')}
mech = [p for p in mech_all if is_mech(p)]

def referencing_docs(path):
    # その機構ファイルを basename で参照している .md を repo 全体から、参照回数つきで拾う。
    # 回数は「説明 doc(実質的に語る = 多参照)」と「索引の1行言及」を見分ける payoff 信号。
    base = os.path.basename(path)
    counts = {}
    try:
        out = subprocess.run(['git', 'grep', '-c', '-F', base, '--', '*.md'],
                             capture_output=True, text=True)
    except Exception:
        return counts
    for ln in out.stdout.splitlines():
        # git grep -c の出力は "path:count"
        p, _, c = ln.rpartition(':')
        if p and c.isdigit():
            counts[p] = int(c)
    return counts

candidates = []
for m in mech:
    counts = referencing_docs(m)
    if not counts:
        continue                    # 説明 doc が無い機構は対象外(ただのコード変更は flag しない)
    stale = sorted(((d, n) for d, n in counts.items() if d not in changed_docs),
                   key=lambda x: (-x[1], x[0]))   # 参照回数の多い順 = 説明 doc らしさの順
    if stale:
        candidates.append((m, stale))

if not candidates:
    print('drift: 候補なし(変更機構の説明 doc は同じ scope で追従済み)')
else:
    print(f'drift: doc-code 協調ドリフト候補 {len(candidates)} 件'
          '(機構は変わったが説明 doc は同 scope に無い ── 多参照の doc が説明 doc らしい。ripple-check で読んで判断)')
    for m, stale in candidates:
        print(f'  {m}')
        for d, n in stale:
            print(f'    ↳ 参照 doc(未変更・{n}回参照): {d}')
PY
rc=$?
rm -f "$cf" "$mf"
exit $rc
