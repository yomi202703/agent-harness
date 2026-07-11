#!/bin/sh
# test-forge 回収の変異(mutation)オラクル gate。usage: sh scripts/mutate_gate.sh <worktree> <target_src> <test_cmd> [min_kills]
#
# 芯: worker が書いたテストが「本物のオラクルか(実際にコードの挙動を検証しているか)」を機械で確かめる ──
# LLM 生成テストは現在の挙動をそのまま assert してカバレッジは稼ぐが欠陥を検出しない(沈黙失敗)のが実測の失敗モード。
# それを殴る唯一の信号が変異スコア: わざと1箇所壊した source でテストが fail するか(=変異体を殺せるか)。
# repro_gate.sh の反転 ── あちらは「未改変 base で PoC が再現するか」、こちらは「変異させた source でテストが落ちるか」。
# triage_gate.sh(repo の green gate = 回帰)とは別物・両者 AND で回収可否を判断する。
#
# 引数:
#   worktree    worker の隔離 worktree(テストと対象 source がここにある)
#   target_src  worktree 相対の変異対象 source(テストが検証すべきコード)
#   test_cmd    テストの実行コマンド(cwd = worktree で sh -c 実行)
#               規約: 正しい source で0・壊れた source で非0(挙動を assert する本物のテスト)
#   min_kills   pass に要する最小 kill 数(既定 1 ── 「1つでも殺せば非空虚」の必要条件・過学習した空虚テストを弾く)
#
# 判定(GATE: を1行・exit code で機械が拾える):
#   GATE: pass (oracle-strong)      未変異でテスト pass かつ変異体を min_kills 以上 kill ── 本物のオラクル      exit 0
#   GATE: fail (vacuous)            未変異で pass だが全変異体が生存(kill 0)── 何も検証しない空虚テスト        exit 1
#   GATE: fail (fails-on-correct)   未変異の正しい source でテストが落ちる ── テスト自体が壊れている            exit 1
#   GATE: error                     対象/テスト不在・変異点ゼロ・生成失敗                                        exit 2
#
# 反肥大 gate: 判定は決定論の必要条件(≥min_kills kill)のみ ── 等価変異体(挙動を変えない変異=テストの穴でない)の
# 判別や高次変異は機械でやらず、反証専任 adversary(templates/mutant-adversary-prompt.md)の LLM 判断に委ねる。
# repro_gate(必要条件)+ verifier(判断)の分担と同型。

wt="$1"; target="$2"; test_cmd="$3"; min_kills="${4:-1}"

if [ -z "$wt" ] || [ ! -d "$wt" ] || [ -z "$target" ] || [ -z "$test_cmd" ]; then
  echo "usage: sh scripts/mutate_gate.sh <worktree> <target_src> <test_cmd> [min_kills]" >&2
  exit 64
fi
if [ ! -f "$wt/$target" ]; then
  echo "GATE: error (target_src 不在: $target)"; exit 2
fi

log="$(mktemp)"

# 1. 未変異(正しい source)でテストを流す ── ここで落ちるテストは壊れている
( cd "$wt" && sh -c "$test_cmd" ) >"$log" 2>&1
rc_clean=$?
echo "[clean] test rc=$rc_clean" >>"$log"
if [ "$rc_clean" -ne 0 ]; then
  echo "GATE: fail (fails-on-correct ── 未変異の正しい source でテストが落ちる・テスト自体が壊れている)"
  tail -n 20 "$log"; rm -f "$log"; exit 1
fi

# 2. 単一箇所変異体を列挙(stdlib python のみ・1変異=1箇所 = Competent Programmer Hypothesis)
mutdir="$(mktemp -d)"
count="$(python3 - "$wt/$target" "$mutdir" 40 <<'PY'
import re, sys
src_path, outdir, cap = sys.argv[1], sys.argv[2], int(sys.argv[3])
text = open(src_path, encoding='utf-8', errors='surrogatepass').read()
# longest-first の交替 ── <= を < が食う overlap を tokenizer 的に防ぐ。挙動を変えるが構文を壊しにくい演算子に限る。
# C系(比較/論理/真偽値)に加え shell の test 演算子(-eq/-ne/-lt.. -z/-n)も ── ivy の harness 層は大半が
# shell スクリプトで、分岐は [ "$x" -eq 0 ] 型。前後空白/括弧を lookaround で要求し token 誤爆を防ぐ(dogfood 発・decisions 2026-07-11)。
MASTER = re.compile(r'===|!==|<=|>=|==|!=|&&|\|\||<|>|\btrue\b|\bfalse\b|\bTrue\b|\bFalse\b|\band\b|\bor\b'
                    r'|(?<=[\s(])-(?:eq|ne|lt|le|gt|ge|z|n)(?=[\s)])')
REPL = {'===':'!==','!==':'===','<=':'>','>=':'<','==':'!=','!=':'==','&&':'||','||':'&&',
        '<':'>','>':'<','true':'false','false':'true','True':'False','False':'True','and':'or','or':'and',
        '-eq':'-ne','-ne':'-eq','-lt':'-ge','-ge':'-lt','-gt':'-le','-le':'-gt','-z':'-n','-n':'-z'}
n = 0
for m in MASTER.finditer(text):
    tok = m.group()
    if tok not in REPL:
        continue
    mutant = text[:m.start()] + REPL[tok] + text[m.end():]
    if mutant == text:
        continue
    with open(f'{outdir}/mutant_{n}', 'w', encoding='utf-8', errors='surrogatepass') as f:
        f.write(mutant)
    n += 1
    if n >= cap:
        break
print(n)
PY
)"
if [ -z "$count" ] || [ "$count" -eq 0 ]; then
  echo "GATE: error (変異点ゼロ ── target に変異可能な演算子が無い/対象誤り: $target)"
  rm -rf "$mutdir"; rm -f "$log"; exit 2
fi
echo "[mutants] generated=$count" >>"$log"

# 3. 各変異体を in-place で差し込み、テストが落ちる(=kill)か数える。原本は trap で必ず復元。
orig="$(mktemp)"; cp "$wt/$target" "$orig"
trap 'cp "$orig" "$wt/$target"; rm -f "$orig"' EXIT INT TERM
killed=0; survived=0; i=0
while [ "$i" -lt "$count" ]; do
  cp "$mutdir/mutant_$i" "$wt/$target"
  ( cd "$wt" && sh -c "$test_cmd" ) >/dev/null 2>&1
  if [ $? -ne 0 ]; then killed=$((killed+1)); else survived=$((survived+1)); fi
  i=$((i+1))
done
cp "$orig" "$wt/$target"   # 明示復元(trap は保険)
echo "[score] killed=$killed survived=$survived / $count" >>"$log"
rm -rf "$mutdir"

# 4. 判定 ── 「1つでも殺す」を非空虚の必要条件に(等価変異体の判別は adversary の LLM に委ねる)
if [ "$killed" -ge "$min_kills" ]; then
  echo "GATE: pass (oracle-strong ── 未変異 pass・変異体 $killed/$count kill≥$min_kills = 挙動を検証する本物)"
  tail -n 20 "$log"; rm -f "$log"; exit 0
fi
echo "GATE: fail (vacuous ── 未変異 pass だが変異体を1つも殺せない=何も検証しない空虚テスト・過学習の疑い)"
tail -n 20 "$log"; rm -f "$log"; exit 1
