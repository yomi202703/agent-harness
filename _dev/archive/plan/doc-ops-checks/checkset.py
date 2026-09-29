# _dev/plan/doc-ops-skill.md が呼ぶ検査たちの、顔ぶれそのもの。
# 走らせ方: 単体では走らない ── 同じ directory の検査が `import checkset` する
# (`python3 _dev/plan/doc-ops-checks/<x>.py` で走らせる限り sys.path[0] がこの dir)。
# 検査を1本足すとき・減らすときに直すのは、この file の CHECKS だけ。

CHECKS_DIR = "_dev/plan/doc-ops-checks/"

# 計画 Phase 0 の Targets が名指す顔ぶれ。ここを prefix(`startswith`)で許していた
# 間は、検査を1本**消した**走行と1本**足した**走行がどちらも素通りした ── 凍結が
# 始まるのは Phase 0 の commit からなので、その前に判定そのものを差し替える窓が
# 開いていた(seats round 55: coldread・attacker が同じ穴を別の経路で指した)。
# 数え上げは prefix より手間が多い代わりに、その窓を閉じる。
CHECKS = tuple(CHECKS_DIR + n for n in (
    "checkset.py",
    "precondition.py",
    "baseline.sh",
    "phase0.py",
    "phase1.py",
    "phase2.py",
    "phase3.py",
    "phase4.py",
    "phase5.py",
    "phase5_commits.py",
))


def set_errors(root):
    """検査 directory の中身が CHECKS ちょうどでなければ、その差を並べて返す。

    `root` は repo の toplevel。commit されているかどうかは見ない ── 見るのは
    「判定を下す file の顔ぶれ」で、それが揃っていない状態で先へ進めば、凍結は
    揃っていない顔ぶれのほうを正本にしてしまう。
    """
    import pathlib
    d = pathlib.Path(root) / CHECKS_DIR
    if not d.is_dir():
        return [f"{CHECKS_DIR} does not exist"]
    have = {CHECKS_DIR + p.name for p in d.iterdir() if p.is_file()}
    want = set(CHECKS)
    out = []
    for p in sorted(want - have):
        out.append(f"missing check: {p}")
    for p in sorted(have - want):
        out.append(f"unnamed file under the checks dir: {p} "
                   "(add it to checkset.CHECKS and to the plan's Phase 0 Targets, or delete it)")
    return out


# Phase 0〜4 の label。`confirmation` field がこの顔ぶれと過不足なく一致することを、
# Phase 5 の検査(`LEDGER-GREW`)と commit 後の検査(`COMMITS-FINAL-OK`)の**両方**が
# 見る。手で写した一覧を2つ置かない ── round 56 がその代償を出した: phase5.py だけを
# 38 に直して phase5_commits.py の写しを直し忘れ、正しく書いた `confirmation` が
# commit **前**の検査を通り、commit **後**の検査に拒まれる状態になっていた。
# 検査 script は Phase 0 から凍結されているので、executor にはそれを直す道が無く、
# その走行は詰む。4席のうち4席が同じ round でこれを指した。
#
# だから写さない ── 各 phase の検査 script が持つ `WANT` そのものから読み出す。
# 読めなければ例外を上げる(fail-closed)。黙って短い一覧を返すと、`confirmation` の
# 照合が「足りない label を見逃す」側へ倒れる。
PHASE_SCRIPTS = ("phase0.py", "phase1.py", "phase2.py", "phase3.py", "phase4.py")

# precondition.py はどの phase の `WANT` にも入らない ── Phase 0 の**前**に単体で
# 走って1語だけを出す検査なので、phase0.py の一覧には現れない。
PRE_LABEL = "PRECONDITION-CLEAN"


def labels(root="."):
    """Phase 0〜4 の label を、各検査 script の `WANT` から読み出して順に畳む。"""
    import pathlib
    import re
    out = [PRE_LABEL]
    for name in PHASE_SCRIPTS:
        p = pathlib.Path(root) / CHECKS_DIR / name
        src = p.read_text(encoding="utf-8")
        m = re.search(r"^WANT = \[(.*?)\]", src, re.S | re.M)
        if not m:
            raise ValueError(f"{p}: no `WANT = [...]` to read the phase's labels from")
        got = re.findall(r"'([A-Z][A-Z0-9-]+)'", m.group(1))
        if not got:
            raise ValueError(f"{p}: its `WANT` holds no label names")
        out += got
    seen, uniq = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def head_errors(root="."):
    """作業 tree の検査 script が HEAD の姿と1 byte でも違えば、その差を並べて返す。

    `set_errors` は顔ぶれを見る。こちらは**中身**を見る ── 顔ぶれだけを守っても、
    検査を1本**弱めて**から Phase 0 が commit すれば、以降の凍結はその弱めた姿を
    正本にする。検査が自分で自分を祝福する道であり、赤を消すために検査を書き換える
    道が計画の散文を書き換える道より広く開いていた(seats round 56、coldread 席)。

    比べ先が HEAD なのは、この検査 script 群が計画と同じく**走行の前から commit
    されている**ため。走行中に検査を直す正しい道は無い ── 直す必要が出たのなら、
    それは計画の穴なので止めて owner に返す、というのが Global Constraints の1番。
    """
    import subprocess
    out = []
    for path in CHECKS:
        here = subprocess.run(["git", "-C", str(root), "hash-object", path],
                              capture_output=True, text=True)
        there = subprocess.run(["git", "-C", str(root), "rev-parse", f"HEAD:{path}"],
                               capture_output=True, text=True)
        if here.returncode != 0:
            out.append(f"cannot hash {path}: {here.stderr.strip()[:120]}")
            continue
        if there.returncode != 0:
            out.append(f"{path} is not in HEAD; the checks are committed before the run starts, "
                       "so a check that exists only in the working tree has not been reviewed")
            continue
        if here.stdout.strip() != there.stdout.strip():
            out.append(f"{path} differs from HEAD. The checks are the judgment; this plan freezes "
                       "them exactly as it freezes its own prose. If a check is wrong, that is a "
                       "hole in the plan -- stop and take it to the owner (Global Constraints 1).")
    return out
